from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..alertas import TIPOS
from ..auditoria import registrar
from ..banco import sessao_do_banco
from ..modelos import Alerta, Alvo, Modo, Operador, RegraDeAlerta, agora
from ..seguranca import operador_atual

rota = APIRouter(prefix="/api", tags=["alertas"])


class NovaRegra(BaseModel):
    tipo: str
    parametro: str = Field("", max_length=200)


class RegraSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tipo: str
    parametro: str
    criada_em: datetime


class AlertaSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    alvo_id: int
    alvo_nome: str = ""
    coleta_id: int | None
    tipo: str
    titulo: str
    itens: list
    total: int
    criado_em: datetime
    lido_em: datetime | None
    lido_por: str


def _alvo(s: Session, alvo_id: int) -> Alvo:
    alvo = s.get(Alvo, alvo_id)
    if not alvo:
        raise HTTPException(404, "Alvo não encontrado.")
    return alvo


@rota.get("/tipos-de-alerta")
def tipos(operador: Operador = Depends(operador_atual)):
    return [{"tipo": t, **d} for t, d in TIPOS.items()]


@rota.get("/alvos/{alvo_id}/regras", response_model=list[RegraSaida])
def listar_regras(alvo_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    _alvo(s, alvo_id)
    return s.scalars(select(RegraDeAlerta).where(RegraDeAlerta.alvo_id == alvo_id).order_by(RegraDeAlerta.id)).all()


@rota.post("/alvos/{alvo_id}/regras", response_model=RegraSaida, status_code=201)
def criar_regra(alvo_id: int, nova: NovaRegra, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    alvo = _alvo(s, alvo_id)
    tipo = TIPOS.get(nova.tipo)
    if not tipo:
        raise HTTPException(422, "Tipo de alerta desconhecido.")
    if alvo.modo == Modo.pessoa and not tipo["pessoa"]:
        raise HTTPException(422, f"{tipo['rotulo']} não vale para pessoa: olharia o que outras pessoas citam, não a própria pessoa.")
    parametro = nova.parametro.strip()
    if tipo["parametro"] and len(parametro) < 2:
        raise HTTPException(422, "Informe o termo, com pelo menos 2 caracteres.")
    if not tipo["parametro"]:
        parametro = ""
    repetida = s.scalars(select(RegraDeAlerta).where(RegraDeAlerta.alvo_id == alvo_id, RegraDeAlerta.tipo == nova.tipo, func.lower(RegraDeAlerta.parametro) == parametro.lower())).first()
    if repetida:
        raise HTTPException(409, "Essa regra já existe neste alvo.")
    regra = RegraDeAlerta(alvo_id=alvo_id, tipo=nova.tipo, parametro=parametro, criada_por=operador.id)
    s.add(regra)
    s.flush()
    registrar(s, "regra.criada", operador, alvo_id, {"regra_id": regra.id, "tipo": regra.tipo, "parametro": parametro})
    s.commit()
    return regra


@rota.delete("/regras/{regra_id}", status_code=204)
def apagar_regra(regra_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    regra = s.get(RegraDeAlerta, regra_id)
    if not regra:
        raise HTTPException(404, "Regra não encontrada.")
    registrar(s, "regra.apagada", operador, regra.alvo_id, {"regra_id": regra.id, "tipo": regra.tipo, "parametro": regra.parametro})
    s.delete(regra)
    s.commit()


def _saida(s: Session, alertas: list[Alerta]) -> list[dict]:
    nomes = {a.id: a.nome for a in s.scalars(select(Alvo).where(Alvo.id.in_({x.alvo_id for x in alertas})))}
    return [AlertaSaida.model_validate(a).model_copy(update={"alvo_nome": nomes.get(a.alvo_id, "")}).model_dump() for a in alertas]


@rota.get("/alertas")
def listar_alertas(alvo_id: int | None = None, nao_lidos: bool = False, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    consulta = select(Alerta).order_by(Alerta.id.desc()).limit(300)
    if alvo_id is not None:
        consulta = consulta.where(Alerta.alvo_id == alvo_id)
    if nao_lidos:
        consulta = consulta.where(Alerta.lido_em.is_(None))
    return _saida(s, list(s.scalars(consulta)))


@rota.get("/alertas/contagem")
def contar(operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    return {"nao_lidos": s.scalar(select(func.count()).select_from(Alerta).where(Alerta.lido_em.is_(None)))}


@rota.post("/alertas/{alerta_id}/lido")
def marcar_lido(alerta_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    alerta = s.get(Alerta, alerta_id)
    if not alerta:
        raise HTTPException(404, "Alerta não encontrado.")
    if alerta.lido_em is None:
        alerta.lido_em, alerta.lido_por = agora(), operador.nome
        registrar(s, "alerta.lido", operador, alerta.alvo_id, {"alerta_id": alerta.id})
        s.commit()
    return _saida(s, [alerta])[0]


@rota.post("/alertas/lidos")
def marcar_todos(alvo_id: int | None = None, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    filtro = [Alerta.lido_em.is_(None)] + ([Alerta.alvo_id == alvo_id] if alvo_id is not None else [])
    ids = list(s.scalars(select(Alerta.id).where(*filtro)))
    if ids:
        s.execute(update(Alerta).where(Alerta.id.in_(ids)).values(lido_em=agora(), lido_por=operador.nome))
        registrar(s, "alerta.lido", operador, alvo_id, {"alertas": ids[:200], "total": len(ids)})
        s.commit()
    return {"marcados": len(ids)}
