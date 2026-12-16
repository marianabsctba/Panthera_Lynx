from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auditoria import conferir
from ..banco import sessao_do_banco
from ..esquemas import RegistroSaida
from ..modelos import Operador, RegistroDeAuditoria
from ..seguranca import operador_atual

rota = APIRouter(prefix="/api/auditoria", tags=["auditoria"])


@rota.get("", response_model=list[RegistroSaida])
def listar(
    alvo_id: int | None = None,
    limite: int = Query(default=200, ge=1, le=1000),
    operador: Operador = Depends(operador_atual),
    s: Session = Depends(sessao_do_banco),
):
    consulta = select(RegistroDeAuditoria).order_by(RegistroDeAuditoria.id.desc()).limit(limite)
    if alvo_id is not None:
        consulta = consulta.where(RegistroDeAuditoria.alvo_id == alvo_id)
    return s.scalars(consulta).all()


@rota.get("/conferir")
def conferir_corrente(operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    return conferir(s)
