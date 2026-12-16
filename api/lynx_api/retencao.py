from sqlalchemy import select
from sqlalchemy.orm import Session

from . import arquivos
from .auditoria import registrar
from .modelos import Alvo, agora


def apagar_vencidos(s: Session) -> int:
    """Apaga os alvos cujo prazo de retenção acabou. A auditoria guarda só o fato, sem os dados do alvo."""
    vencidos = s.scalars(select(Alvo).where(Alvo.expira_em < agora())).all()
    for alvo in vencidos:
        registrar(s, "alvo.apagado_por_retencao", alvo_id=alvo.id, detalhe={"modo": alvo.modo.value})
        s.delete(alvo)
    s.commit()
    for alvo in vencidos:
        arquivos.apagar_do_alvo(alvo.id)
    return len(vencidos)
