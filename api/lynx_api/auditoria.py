import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .modelos import Operador, RegistroDeAuditoria, agora

GENESE = "0" * 64


def _instante(d: datetime) -> str:
    # O SQLite devolve a data sem fuso: normaliza pra o hash ser o mesmo na gravação e na conferência.
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _calcular(r: RegistroDeAuditoria) -> str:
    conteudo = json.dumps(
        {
            "anterior": r.hash_anterior,
            "quando": _instante(r.quando),
            "operador_id": r.operador_id,
            "operador_nome": r.operador_nome,
            "acao": r.acao,
            "alvo_id": r.alvo_id,
            "detalhe": r.detalhe,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(conteudo.encode()).hexdigest()


def registrar(
    s: Session,
    acao: str,
    operador: Operador | None = None,
    alvo_id: int | None = None,
    detalhe: dict | None = None,
) -> RegistroDeAuditoria:
    """Grava na mesma transação de quem chama: se a ação não for gravada, o registro também não é."""
    ultimo = s.scalars(select(RegistroDeAuditoria).order_by(RegistroDeAuditoria.id.desc()).limit(1).with_for_update()).first()
    r = RegistroDeAuditoria(
        quando=agora(),
        operador_id=operador.id if operador else None,
        operador_nome=operador.nome if operador else "sistema",
        acao=acao,
        alvo_id=alvo_id,
        detalhe=detalhe or {},
        hash_anterior=ultimo.hash if ultimo else GENESE,
    )
    r.hash = _calcular(r)
    s.add(r)
    s.flush()
    return r


def conferir(s: Session) -> dict:
    """Refaz a corrente inteira. Devolve o primeiro registro que não bate, se houver."""
    anterior = GENESE
    total = 0
    for r in s.scalars(select(RegistroDeAuditoria).order_by(RegistroDeAuditoria.id)):
        total += 1
        if r.hash_anterior != anterior or _calcular(r) != r.hash:
            return {"integra": False, "registros": total, "quebra_em": r.id}
        anterior = r.hash
    return {"integra": True, "registros": total, "quebra_em": None}
