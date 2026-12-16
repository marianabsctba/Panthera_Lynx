from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auditoria import registrar
from ..banco import sessao_do_banco
from ..coleta.registro import COLETORES
from ..modelos import Achado, Alvo, Coleta, EstadoDaColeta, Operador
from ..seguranca import operador_atual

rota = APIRouter(prefix="/api", tags=["coletas"])


class PedidoDeColeta(BaseModel):
    coletores: list[str] = Field(min_length=1, max_length=10)


class ColetaSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    coletor: str
    estado: EstadoDaColeta
    pedida_por: int | None
    pedida_em: datetime
    iniciada_em: datetime | None
    terminada_em: datetime | None
    resumo: dict
    erro: str


class AchadoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    coletor: str
    tipo: str
    fonte: str
    url: str
    titulo: str
    trecho: str
    dados: dict
    hash_conteudo: str
    primeira_vez: datetime
    ultima_vez: datetime


@rota.get("/coletores")
def listar_coletores(operador: Operador = Depends(operador_atual)):
    return [{"nome": c.nome, "rotulo": c.rotulo, "descricao": c.descricao, "modos": sorted(m.value for m in c.modos), "precisa": list(c.precisa), "intervalo_continuo_h": c.intervalo_continuo_h} for c in COLETORES.values()]


def _alvo(s: Session, alvo_id: int) -> Alvo:
    alvo = s.get(Alvo, alvo_id)
    if not alvo:
        raise HTTPException(404, "Alvo não encontrado.")
    return alvo


@rota.post("/alvos/{alvo_id}/coletas", response_model=list[ColetaSaida], status_code=201)
def pedir(alvo_id: int, pedido: PedidoDeColeta, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    alvo = _alvo(s, alvo_id)
    criadas = []
    for nome in dict.fromkeys(pedido.coletores):
        coletor = COLETORES.get(nome)
        if not coletor:
            raise HTTPException(422, f"Coletor desconhecido: {nome}.")
        if alvo.modo not in coletor.modos:
            raise HTTPException(422, f"O coletor {coletor.rotulo} não vale para este modo.")
        if not coletor.pode_rodar(alvo):
            raise HTTPException(422, f"O coletor {coletor.rotulo} precisa de pelo menos um item em {' ou '.join(coletor.precisa)}.")
        ativa = s.scalars(
            select(Coleta).where(Coleta.alvo_id == alvo.id, Coleta.coletor == nome, Coleta.estado.in_([EstadoDaColeta.pendente, EstadoDaColeta.em_andamento]))
        ).first()
        if ativa:
            raise HTTPException(409, f"Já existe uma coleta de {coletor.rotulo} em andamento para este alvo.")
        c = Coleta(alvo_id=alvo.id, coletor=nome, pedida_por=operador.id)
        s.add(c)
        s.flush()
        registrar(s, "coleta.pedida", operador, alvo.id, {"coleta_id": c.id, "coletor": nome})
        criadas.append(c)
    s.commit()
    return criadas


@rota.get("/alvos/{alvo_id}/coletas", response_model=list[ColetaSaida])
def listar_coletas(alvo_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    _alvo(s, alvo_id)
    return s.scalars(select(Coleta).where(Coleta.alvo_id == alvo_id).order_by(Coleta.id.desc()).limit(50)).all()


@rota.get("/alvos/{alvo_id}/achados", response_model=list[AchadoSaida])
def listar_achados(alvo_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    _alvo(s, alvo_id)
    return s.scalars(select(Achado).where(Achado.alvo_id == alvo_id).order_by(Achado.coletor, Achado.fonte, Achado.id)).all()
