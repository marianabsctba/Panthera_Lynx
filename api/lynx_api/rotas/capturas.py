"""Captura assistida: a extensão envia o que o operador viu; a console mostra e confere."""

import base64
import binascii
import hashlib
import json
from datetime import datetime, timezone
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import arquivos, config
from ..auditoria import registrar
from ..banco import sessao_do_banco
from ..modelos import Alvo, Captura, ChaveDaExtensao, Operador, agora
from ..seguranca import gerar_chave_da_extensao, operador_atual, operador_da_extensao

rota = APIRouter(prefix="/api", tags=["capturas"])

PNG = b"\x89PNG\r\n\x1a\n"


def _instante(d: datetime) -> str:
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def manifesto(c: Captura) -> str:
    conteudo = json.dumps(
        {
            "alvo_id": c.alvo_id,
            "operador_nome": c.operador_nome,
            "url": c.url,
            "titulo": c.titulo,
            "capturada_em": _instante(c.capturada_em),
            "recebida_em": _instante(c.recebida_em),
            "imagem_sha256": c.imagem_sha256,
            "html_sha256": c.html_sha256,
            "nota": c.nota,
            "texto_selecionado": c.texto_selecionado,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(conteudo.encode()).hexdigest()


# Chave da extensão, gerada pela console


@rota.get("/conta/chave-extensao")
def estado_da_chave(operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    c = s.scalars(select(ChaveDaExtensao).where(ChaveDaExtensao.operador_id == operador.id, ChaveDaExtensao.revogada.is_(False))).first()
    return {"ativa": bool(c), "criada_em": c.criada_em if c else None, "usada_em": c.usada_em if c else None}


@rota.post("/conta/chave-extensao", status_code=201)
def nova_chave(operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    chave = gerar_chave_da_extensao(s, operador)
    registrar(s, "chave.criada", operador)
    s.commit()
    return {"chave": chave}


@rota.delete("/conta/chave-extensao", status_code=204)
def revogar_chave(operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    for c in s.scalars(select(ChaveDaExtensao).where(ChaveDaExtensao.operador_id == operador.id, ChaveDaExtensao.revogada.is_(False))):
        c.revogada = True
    registrar(s, "chave.revogada", operador)
    s.commit()


# Rotas da extensão (chave no cabeçalho Authorization)


@rota.get("/extensao/eu")
def extensao_eu(operador: Operador = Depends(operador_da_extensao)):
    return {"nome": operador.nome}


@rota.get("/extensao/alvos")
def extensao_alvos(operador: Operador = Depends(operador_da_extensao), s: Session = Depends(sessao_do_banco)):
    return [{"id": a.id, "nome": a.nome, "modo": a.modo.value} for a in s.scalars(select(Alvo).order_by(Alvo.nome))]


class NovaCaptura(BaseModel):
    alvo_id: int
    url: str = Field(max_length=2000)
    titulo: str = Field(default="", max_length=500)
    capturada_em: datetime
    nota: str = Field(default="", max_length=5000)
    texto_selecionado: str = Field(default="", max_length=20000)
    imagem_base64: str
    html: str
    imagem_sha256: str = Field(min_length=64, max_length=64)
    html_sha256: str = Field(min_length=64, max_length=64)
    agente: str = Field(default="", max_length=400)

    @field_validator("url")
    @classmethod
    def _so_web(cls, v: str) -> str:
        if urlsplit(v).scheme not in ("http", "https"):
            raise ValueError("Só páginas http ou https podem ser capturadas.")
        return v


@rota.post("/extensao/capturas", status_code=201)
def receber(dados: NovaCaptura, operador: Operador = Depends(operador_da_extensao), s: Session = Depends(sessao_do_banco)):
    alvo = s.get(Alvo, dados.alvo_id)
    if not alvo:
        raise HTTPException(404, "Alvo não encontrado.")

    texto_imagem = dados.imagem_base64.split(",", 1)[1] if dados.imagem_base64.startswith("data:") else dados.imagem_base64
    try:
        imagem = base64.b64decode(texto_imagem, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "Imagem em base64 inválida.") from None
    if not imagem.startswith(PNG):
        raise HTTPException(422, "A imagem precisa ser PNG.")
    if len(imagem) > config.CAPTURA_IMAGEM_MAXIMA:
        raise HTTPException(413, "Imagem grande demais.")
    html = dados.html.encode()
    if len(html) > config.CAPTURA_HTML_MAXIMO:
        raise HTTPException(413, "HTML grande demais.")

    # O navegador calculou os hashes antes de enviar; se não baterem, algo mudou no caminho.
    if hashlib.sha256(imagem).hexdigest() != dados.imagem_sha256.lower() or hashlib.sha256(html).hexdigest() != dados.html_sha256.lower():
        raise HTTPException(422, "Os hashes enviados não conferem com os arquivos recebidos.")

    imagem_sha = arquivos.guardar(alvo.id, imagem, "png")
    html_sha = arquivos.guardar(alvo.id, html, "html")
    c = Captura(
        alvo_id=alvo.id,
        operador_id=operador.id,
        operador_nome=operador.nome,
        url=dados.url,
        titulo=dados.titulo,
        nota=dados.nota,
        texto_selecionado=dados.texto_selecionado,
        capturada_em=dados.capturada_em,
        imagem_sha256=imagem_sha,
        imagem_bytes=len(imagem),
        html_sha256=html_sha,
        html_bytes=len(html),
        agente=dados.agente,
        recebida_em=agora(),
    )
    c.hash_manifesto = manifesto(c)
    s.add(c)
    s.flush()
    registrar(s, "captura.recebida", operador, alvo.id, {"captura_id": c.id, "url": c.url[:300], "hash_manifesto": c.hash_manifesto})
    s.commit()
    return {"id": c.id, "hash_manifesto": c.hash_manifesto}


# Console


class CapturaSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    operador_nome: str
    url: str
    titulo: str
    nota: str
    texto_selecionado: str
    capturada_em: datetime
    recebida_em: datetime
    imagem_sha256: str
    imagem_bytes: int
    html_sha256: str
    html_bytes: int
    agente: str
    hash_manifesto: str


@rota.get("/alvos/{alvo_id}/capturas", response_model=list[CapturaSaida])
def listar(alvo_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    if not s.get(Alvo, alvo_id):
        raise HTTPException(404, "Alvo não encontrado.")
    return s.scalars(select(Captura).where(Captura.alvo_id == alvo_id).order_by(Captura.id.desc())).all()


def _captura(s: Session, captura_id: int) -> Captura:
    c = s.get(Captura, captura_id)
    if not c:
        raise HTTPException(404, "Captura não encontrada.")
    return c


@rota.get("/capturas/{captura_id}/imagem")
def imagem(captura_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    c = _captura(s, captura_id)
    p = arquivos.caminho(c.alvo_id, c.imagem_sha256, "png")
    if not p.exists():
        raise HTTPException(410, "Arquivo da imagem sumiu.")
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "private, no-store"})


@rota.get("/capturas/{captura_id}/html")
def html(captura_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    c = _captura(s, captura_id)
    p = arquivos.caminho(c.alvo_id, c.html_sha256, "html")
    if not p.exists():
        raise HTTPException(410, "Arquivo do HTML sumiu.")
    registrar(s, "captura.baixada", operador, c.alvo_id, {"captura_id": c.id})
    s.commit()
    # Sempre como download, nunca aberto aqui: o HTML capturado é de terceiros e pode ter script.
    return FileResponse(
        p,
        media_type="application/octet-stream",
        filename=f"captura-{c.id}-{c.html_sha256[:12]}.html",
        headers={"Content-Security-Policy": "sandbox", "Cache-Control": "private, no-store"},
    )


@rota.get("/capturas/{captura_id}/conferir")
def conferir(captura_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    c = _captura(s, captura_id)
    imagem_ok = arquivos.sha_do_arquivo(arquivos.caminho(c.alvo_id, c.imagem_sha256, "png")) == c.imagem_sha256
    html_ok = arquivos.sha_do_arquivo(arquivos.caminho(c.alvo_id, c.html_sha256, "html")) == c.html_sha256
    manifesto_ok = manifesto(c) == c.hash_manifesto
    return {"imagem": imagem_ok, "html": html_ok, "manifesto": manifesto_ok, "integra": imagem_ok and html_ok and manifesto_ok}
