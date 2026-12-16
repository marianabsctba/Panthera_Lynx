import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analise import grafo, linha_do_tempo
from ..auditoria import registrar
from ..banco import sessao_do_banco
from ..modelos import Achado, Alvo, Captura, Modo, Operador, agora
from ..seguranca import operador_atual

rota = APIRouter(prefix="/api", tags=["analise"])


def _dados(s: Session, alvo_id: int) -> tuple[Alvo, list[Achado], list[Captura]]:
    alvo = s.get(Alvo, alvo_id)
    if not alvo:
        raise HTTPException(404, "Alvo não encontrado.")
    achados = list(s.scalars(select(Achado).where(Achado.alvo_id == alvo_id)))
    capturas = list(s.scalars(select(Captura).where(Captura.alvo_id == alvo_id)))
    return alvo, achados, capturas


@rota.get("/alvos/{alvo_id}/linha-do-tempo")
def ver_linha_do_tempo(alvo_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    alvo, achados, capturas = _dados(s, alvo_id)
    eventos = linha_do_tempo.eventos(achados, capturas)
    return {"eventos": eventos, "padrao": linha_do_tempo.padrao_de_horario(alvo, eventos)}


def _grafo(s: Session, alvo_id: int) -> dict:
    alvo, achados, capturas = _dados(s, alvo_id)
    outros = {}
    if alvo.modo != Modo.pessoa:
        for o in s.scalars(select(Alvo).where(Alvo.id != alvo.id, Alvo.modo != Modo.pessoa)):
            _, oa, oc = _dados(s, o.id)
            outros[o.id] = (o.nome, grafo.ids_para_cruzar(o, oa, oc))
    return grafo.montar(alvo, achados, capturas, outros)


@rota.get("/alvos/{alvo_id}/grafo")
def ver_grafo(alvo_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    return _grafo(s, alvo_id)


@rota.get("/alvos/{alvo_id}/grafo/exportar")
def exportar_grafo(alvo_id: int, operador: Operador = Depends(operador_atual), s: Session = Depends(sessao_do_banco)):
    g = _grafo(s, alvo_id)
    g["alvo_id"] = alvo_id
    g["exportado_em"] = agora().isoformat()
    g["exportado_por"] = operador.nome
    corpo = json.dumps(g, ensure_ascii=False, indent=1).encode()
    registrar(s, "grafo.exportado", operador, alvo_id, {"nos": len(g["nos"]), "arestas": len(g["arestas"])})
    s.commit()
    return Response(corpo, media_type="application/json", headers={"Content-Disposition": f'attachment; filename="lynx-grafo-alvo-{alvo_id}.json"'})
