import hashlib
import hmac
import secrets
from datetime import timedelta

from fastapi import Cookie, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from . import config
from .banco import sessao_do_banco
from .modelos import Operador, Sessao, agora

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
