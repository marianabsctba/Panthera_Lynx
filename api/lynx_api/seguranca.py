import hashlib
import hmac
import secrets
from datetime import timedelta

from fastapi import Cookie, Depends, Header, HTTPException, Response
from sqlalchemy.orm import Session

from . import config
from .banco import sessao_do_banco
from .modelos import ChaveDaExtensao, Operador, Sessao, agora

COOKIE = "lynx_sessao"

# scrypt da biblioteca padrão: sem dependência a mais e resistente a GPU.
_N, _R, _P = 2**15, 8, 1


def gerar_hash_de_senha(senha: str) -> str:
    sal = secrets.token_bytes(16)
    chave = hashlib.scrypt(senha.encode(), salt=sal, n=_N, r=_R, p=_P, maxmem=64 * 1024 * 1024)
    return f"scrypt${_N}${_R}${_P}${sal.hex()}${chave.hex()}"


def conferir_senha(senha: str, guardado: str) -> bool:
    try:
        _, n, r, p, sal, chave = guardado.split("$")
        calculada = hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal), n=int(n), r=int(r), p=int(p), maxmem=64 * 1024 * 1024)
    except ValueError:
        return False
    return hmac.compare_digest(calculada.hex(), chave)


def _hash_do_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def abrir_sessao(s: Session, operador: Operador, resposta: Response) -> None:
    token = secrets.token_urlsafe(32)
    s.add(Sessao(token_hash=_hash_do_token(token), operador_id=operador.id, expira_em=agora() + timedelta(hours=config.SESSAO_HORAS)))
    resposta.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=config.COOKIE_SEGURO, max_age=config.SESSAO_HORAS * 3600)


def fechar_sessao(s: Session, token: str | None, resposta: Response) -> None:
    if token:
        sessao = s.get(Sessao, _hash_do_token(token))
        if sessao:
            s.delete(sessao)
    resposta.delete_cookie(COOKIE)


def operador_atual(lynx_sessao: str | None = Cookie(default=None), s: Session = Depends(sessao_do_banco)) -> Operador:
    if not lynx_sessao:
        raise HTTPException(401, "Sem sessão.")
    sessao = s.get(Sessao, _hash_do_token(lynx_sessao))
    if not sessao:
        raise HTTPException(401, "Sessão inválida.")
    expira = sessao.expira_em if sessao.expira_em.tzinfo else sessao.expira_em.replace(tzinfo=agora().tzinfo)
    if expira < agora():
        s.delete(sessao)
        s.commit()
        raise HTTPException(401, "Sessão expirada.")
    operador = s.get(Operador, sessao.operador_id)
    if not operador or not operador.ativo:
        raise HTTPException(401, "Operador inativo.")
    return operador


PREFIXO_DA_CHAVE = "lynx_ext_"


def gerar_chave_da_extensao(s: Session, operador: Operador) -> str:
    """Uma chave ativa por operador: gerar outra revoga a anterior. Só o hash fica guardado."""
    for antiga in s.query(ChaveDaExtensao).filter_by(operador_id=operador.id, revogada=False):
        antiga.revogada = True
    chave = PREFIXO_DA_CHAVE + secrets.token_urlsafe(32)
    s.add(ChaveDaExtensao(operador_id=operador.id, hash=_hash_do_token(chave)))
    return chave


def operador_da_extensao(authorization: str | None = Header(default=None), s: Session = Depends(sessao_do_banco)) -> Operador:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Sem chave da extensão.")
    chave = authorization.removeprefix("Bearer ").strip()
    if not chave.startswith(PREFIXO_DA_CHAVE):
        raise HTTPException(401, "Chave inválida.")
    registro = s.query(ChaveDaExtensao).filter_by(hash=_hash_do_token(chave), revogada=False).first()
    if not registro:
        raise HTTPException(401, "Chave inválida ou revogada.")
    operador = s.get(Operador, registro.operador_id)
    if not operador or not operador.ativo:
        raise HTTPException(401, "Operador inativo.")
    registro.usada_em = agora()
    s.commit()
    return operador
