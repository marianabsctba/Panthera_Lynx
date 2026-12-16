"""Consome a fila de coletas. Roda dentro da API (padrão) ou sozinho: python -m lynx_api.trabalhador"""

import asyncio
import logging
import time
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .alertas import avaliar
from .auditoria import registrar
from .banco import Base, FabricaDeSessao, motor
from .coleta.http import ClienteDeColeta
from .coleta.registro import COLETORES, Saida
from .modelos import Achado, Alvo, Coleta, EstadoDaColeta, agora

log = logging.getLogger("lynx.trabalhador")
ESPERA = 2.0
CONFERIR_AGENDA_A_CADA = 60.0


def agendar_continuas() -> int:
    """Alvo em monitoramento contínuo ganha coleta nova quando o intervalo de cada coletor vence."""
    criadas = 0
    with FabricaDeSessao() as s:
        for alvo in s.scalars(select(Alvo).where(Alvo.monitoramento_continuo.is_(True))):
            for coletor in COLETORES.values():
                if not coletor.intervalo_continuo_h or not coletor.pode_rodar(alvo):
                    continue
                filtro = (Coleta.alvo_id == alvo.id, Coleta.coletor == coletor.nome)
                ativa = s.scalars(select(Coleta.id).where(*filtro, Coleta.estado.in_([EstadoDaColeta.pendente, EstadoDaColeta.em_andamento]))).first()
                if ativa:
                    continue
                ultima = s.scalar(select(func.max(Coleta.pedida_em)).where(*filtro))
                if ultima is not None:
                    if ultima.tzinfo is None:
                        ultima = ultima.replace(tzinfo=agora().tzinfo)
                    if agora() - ultima < timedelta(hours=coletor.intervalo_continuo_h):
                        continue
                c = Coleta(alvo_id=alvo.id, coletor=coletor.nome, pedida_por=None)
                s.add(c)
                s.flush()
                registrar(s, "coleta.agendada", alvo_id=alvo.id, detalhe={"coleta_id": c.id, "coletor": coletor.nome})
                criadas += 1
        s.commit()
    return criadas


def retomar_interrompidas() -> None:
    """Coleta que estava rodando quando o processo caiu volta pra fila."""
    with FabricaDeSessao() as s:
        s.execute(update(Coleta).where(Coleta.estado == EstadoDaColeta.em_andamento).values(estado=EstadoDaColeta.pendente, iniciada_em=None))
        s.commit()


def _pegar_proxima(s: Session) -> Coleta | None:
    consulta = select(Coleta).where(Coleta.estado == EstadoDaColeta.pendente).order_by(Coleta.id).limit(1)
    if s.bind.dialect.name == "postgresql":
        # Vários trabalhadores não pegam a mesma coleta.
        consulta = consulta.with_for_update(skip_locked=True)
    coleta = s.scalars(consulta).first()
    if coleta:
        coleta.estado = EstadoDaColeta.em_andamento
        coleta.iniciada_em = agora()
        s.commit()
    return coleta


def _gravar(s: Session, coleta: Coleta, saida: Saida) -> tuple[list[Achado], int]:
    novos: list[Achado] = []
    vistos_de_novo = 0
    for a in saida.achados:
        existente = s.scalars(select(Achado).where(Achado.alvo_id == coleta.alvo_id, Achado.coletor == coleta.coletor, Achado.url == a.url)).first()
        if existente:
            existente.ultima_vez = agora()
            existente.coleta_id = coleta.id
            existente.titulo, existente.trecho, existente.dados = a.titulo, a.trecho, a.dados
            existente.hash_conteudo = a.hash_conteudo
            vistos_de_novo += 1
        else:
            novo = Achado(alvo_id=coleta.alvo_id, coleta_id=coleta.id, coletor=coleta.coletor, tipo=a.tipo, fonte=a.fonte, url=a.url[:2000], titulo=a.titulo[:500], trecho=a.trecho, dados=a.dados, hash_conteudo=a.hash_conteudo)
            s.add(novo)
            novos.append(novo)
    s.flush()
    return novos, vistos_de_novo


async def executar(coleta_id: int, cliente: ClienteDeColeta) -> None:
    # A sessão não fica aberta durante a rede: no SQLite, uma leitura aberta trava as gravações da API.
    with FabricaDeSessao() as s:
        coleta = s.get(Coleta, coleta_id)
        alvo = s.get(Alvo, coleta.alvo_id) if coleta else None
        if not coleta or not alvo:
            return
        nome_do_coletor = coleta.coletor
        s.expunge(alvo)

    saida: Saida | None = None
    erro = ""
    try:
        coletor = COLETORES.get(nome_do_coletor)
        if not coletor:
            raise ValueError(f"Coletor desconhecido: {nome_do_coletor}")
        saida = await coletor.executar(cliente, alvo)
    except Exception as e:  # noqa: BLE001 - a falha fica registrada na coleta
        log.exception("coleta %s falhou", coleta_id)
        erro = f"{type(e).__name__}: {e}"[:2000]

    with FabricaDeSessao() as s:
        coleta = s.get(Coleta, coleta_id)
        if not coleta:  # o alvo foi apagado enquanto a coleta rodava
            return
        if saida is not None:
            novos, de_novo = _gravar(s, coleta, saida)
            coleta.resumo = {**saida.resumo, "novos": len(novos), "vistos_de_novo": de_novo}
            coleta.estado = EstadoDaColeta.concluida
            alvo = s.get(Alvo, coleta.alvo_id)
            try:
                with s.begin_nested():
                    for alerta in avaliar(s, alvo, coleta, novos):
                        registrar(s, "alerta.disparado", alvo_id=alvo.id, detalhe={"alerta_id": alerta.id, "tipo": alerta.tipo, "total": alerta.total})
            except Exception:  # noqa: BLE001 - erro numa regra não perde a coleta
                log.exception("avaliação de alertas falhou na coleta %s", coleta.id)
        else:
            coleta.estado = EstadoDaColeta.falhou
            coleta.erro = erro
        coleta.terminada_em = agora()
        registrar(s, f"coleta.{coleta.estado.value}", alvo_id=coleta.alvo_id, detalhe={"coleta_id": coleta.id, "coletor": coleta.coletor, "novos": coleta.resumo.get("novos", 0)})
        s.commit()


async def rodar_uma_vez(cliente: ClienteDeColeta) -> bool:
    with FabricaDeSessao() as s:
        coleta = _pegar_proxima(s)
    if not coleta:
        return False
    await executar(coleta.id, cliente)
    return True


async def laco(parar: asyncio.Event | None = None) -> None:
    retomar_interrompidas()
    parar = parar or asyncio.Event()
    ultima_agenda = 0.0
    while not parar.is_set():
        try:
            if time.monotonic() - ultima_agenda >= CONFERIR_AGENDA_A_CADA:
                ultima_agenda = time.monotonic()
                agendar_continuas()
            async with ClienteDeColeta() as cliente:
                while not parar.is_set() and await rodar_uma_vez(cliente):
                    pass
        except Exception:  # noqa: BLE001 - o laço não pode morrer
            log.exception("erro no trabalhador")
        try:
            await asyncio.wait_for(parar.wait(), timeout=ESPERA)
        except TimeoutError:
            pass


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    Base.metadata.create_all(motor)
    asyncio.run(laco())
