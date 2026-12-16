from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auditoria import registrar
from ..banco import sessao_do_banco
from ..esquemas import Entrada, OperadorSaida
from ..modelos import Operador
from ..seguranca import COOKIE, abrir_sessao, conferir_senha, fechar_sessao, operador_atual

rota = APIRouter(prefix="/api", tags=["sessão"])


@rota.post("/entrar", response_model=OperadorSaida)
def entrar(dados: Entrada, resposta: Response, s: Session = Depends(sessao_do_banco)):
    operador = s.scalars(select(Operador).where(Operador.email == dados.email.strip().lower())).first()
    if not operador or not operador.ativo or not conferir_senha(dados.senha, operador.senha_hash):
        registrar(s, "sessao.falha", detalhe={"email": dados.email.strip().lower()[:200]})
        s.commit()
        raise HTTPException(401, "E-mail ou senha incorretos.")
    abrir_sessao(s, operador, resposta)
    registrar(s, "sessao.entrou", operador)
    s.commit()
    return operador


@rota.post("/sair", status_code=204)
def sair(resposta: Response, lynx_sessao: str | None = Cookie(default=None), s: Session = Depends(sessao_do_banco)):
    fechar_sessao(s, lynx_sessao, resposta)
    s.commit()
    resposta.status_code = 204
    return resposta


@rota.get("/eu", response_model=OperadorSaida)
def eu(operador: Operador = Depends(operador_atual)):
    return operador


__all__ = ["rota", "COOKIE"]
