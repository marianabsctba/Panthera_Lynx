import hashlib
import re

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import arquivos
from ..auditoria import registrar
from ..banco import sessao_do_banco
from ..modelos import Alvo, Operador, RegistroDeAuditoria
from ..relatorio import dados, pdf, planilhas
from ..seguranca import operador_atual

rota = APIRouter(prefix="/api", tags=["relatorios"])

FORMATOS = {
    "pdf": ("application/pdf", "pdf"),
    "json": ("application/json", "json"),
    "csv": ("application/zip", "zip"),
}


@rota.get("/alvos/{alvo_id}/relatorio")
def gerar(alvo_id: int, formato: str = Query("pdf", pattern="^(pdf|json|csv)$"), operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    alvo = s.get(Alvo, alvo_id)
    if not alvo:
        raise HTTPException(404, "Alvo não encontrado.")
    conteudo = dados.montar(s, alvo, operador)
    if formato == "pdf":
        corpo = pdf.gerar(conteudo, lambda c: arquivos.caminho(alvo.id, c["imagem_sha256"], "png"))
    elif formato == "json":
        corpo = planilhas.gerar_json(conteudo)
    else:
        corpo = planilhas.gerar_zip(conteudo)
    sha = hashlib.sha256(corpo).hexdigest()
    registrar(s, "relatorio.gerado", operador, alvo.id, {"formato": formato, "sha256": sha, "hash_dos_dados": conteudo["relatorio"]["hash_dos_dados"], "bytes": len(corpo)})
    s.commit()
    tipo, extensao = FORMATOS[formato]
    nome = re.sub(r"[^a-z0-9]+", "-", alvo.nome.lower()).strip("-")[:40] or "alvo"
    return Response(
        corpo,
        media_type=tipo,
        headers={
            "Content-Disposition": f'attachment; filename="lynx-alvo-{alvo.id}-{nome}-{sha[:10]}.{extensao}"',
            "X-Lynx-SHA256": sha,
            "X-Lynx-Hash-Dos-Dados": conteudo["relatorio"]["hash_dos_dados"],
            "Access-Control-Expose-Headers": "X-Lynx-SHA256, X-Lynx-Hash-Dos-Dados",
            "Cache-Control": "private, no-store",
        },
    )


class Conferencia(BaseModel):
    sha256: str


@rota.post("/relatorios/conferir")
def conferir(pedido: Conferencia, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    """Recebe só o hash do arquivo (calculado no navegador) e procura a geração na auditoria."""
    sha = pedido.sha256.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise HTTPException(422, "Hash SHA-256 inválido.")
    for r in s.scalars(select(RegistroDeAuditoria).where(RegistroDeAuditoria.acao == "relatorio.gerado").order_by(RegistroDeAuditoria.id)):
        if r.detalhe.get("sha256") == sha:
            alvo = s.get(Alvo, r.alvo_id) if r.alvo_id else None
            return {
                "encontrado": True,
                "registro_id": r.id,
                "gerado_em": r.quando,
                "gerado_por": r.operador_nome,
                "formato": r.detalhe.get("formato"),
                "hash_dos_dados": r.detalhe.get("hash_dos_dados"),
                "alvo_id": r.alvo_id,
                "alvo_nome": alvo.nome if alvo else None,
            }
    return {"encontrado": False}
