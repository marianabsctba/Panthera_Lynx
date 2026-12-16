from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import arquivos
from ..auditoria import registrar
from ..banco import sessao_do_banco
from ..esquemas import AlvoSaida, NovoAlvo
from ..modelos import Alvo, Modo, Operador, agora
from ..seguranca import operador_atual

rota = APIRouter(prefix="/api/alvos", tags=["alvos"])


@rota.get("", response_model=list[AlvoSaida])
def listar(modo: Modo | None = None, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    consulta = select(Alvo).order_by(Alvo.criado_em.desc())
    if modo:
        consulta = consulta.where(Alvo.modo == modo)
    return s.scalars(consulta).all()


@rota.post("", response_model=AlvoSaida, status_code=201)
def criar(dados: NovoAlvo, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    alvo = Alvo(
        modo=dados.modo,
        nome=dados.nome.strip(),
        identificadores=dados.identificadores.model_dump(),
        finalidade=dados.finalidade.strip(),
        base_legal=dados.base_legal,
        evidencia_base_legal=dados.evidencia_base_legal.strip(),
        monitoramento_continuo=dados.monitoramento_continuo,
        retencao_dias=dados.retencao_dias,
        criado_por=operador.id,
        criado_em=agora(),
        expira_em=agora() + timedelta(days=dados.retencao_dias),
    )
    s.add(alvo)
    s.flush()
    registrar(
        s,
        "alvo.criado",
        operador,
        alvo.id,
        {"modo": alvo.modo.value, "base_legal": alvo.base_legal.value, "monitoramento_continuo": alvo.monitoramento_continuo, "retencao_dias": alvo.retencao_dias},
    )
    s.commit()
    return alvo


@rota.get("/{alvo_id}", response_model=AlvoSaida)
def abrir(alvo_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    alvo = s.get(Alvo, alvo_id)
    if not alvo:
        raise HTTPException(404, "Alvo não encontrado.")
    # Abrir a ficha também fica registrado: quem olhou quem e quando.
    registrar(s, "alvo.consultado", operador, alvo.id)
    s.commit()
    return alvo


@rota.delete("/{alvo_id}", status_code=204)
def apagar(alvo_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    alvo = s.get(Alvo, alvo_id)
    if not alvo:
        raise HTTPException(404, "Alvo não encontrado.")
    registrar(s, "alvo.apagado", operador, alvo.id, {"modo": alvo.modo.value})
    s.delete(alvo)
    s.commit()
    arquivos.apagar_do_alvo(alvo_id)
