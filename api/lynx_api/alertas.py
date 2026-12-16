"""Regras de alerta, avaliadas ao fim de cada coleta. Sem IA: cada alerta diz o que disparou e onde está a prova.

Regras que comparam com o passado (entidade nova, conta nova, pico) só disparam se o alvo já
tinha uma coleta concluída do mesmo coletor: a primeira coleta é a linha de base, senão tudo
seria novidade.
"""

import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .analise.grafo import entidades_do_alvo
from .modelos import Achado, Alerta, Alvo, Captura, Coleta, EstadoDaColeta, Modo, RegraDeAlerta, agora

MAXIMO_DE_ITENS = 50
PICO_MINIMO = 5  # publicações em 24 horas
PICO_VEZES = 3  # vezes a média diária dos 30 dias anteriores

TIPOS = {
    "palavra_chave": {
        "rotulo": "Palavra-chave",
        "descricao": "Publicação ou resultado de busca novo com o termo. Maiúsculas e acentos não importam.",
        "parametro": True,
        "pessoa": True,
    },
    "entidade_nova": {
        "rotulo": "Entidade nova",
        "descricao": "Carteira, domínio, e-mail, IP ou conta citada que ainda não tinha aparecido.",
        "parametro": False,
        "pessoa": False,
    },
    "conta_nova": {
        "rotulo": "Conta nova",
        "descricao": "Conta achada pelo apelido ou conta de rede aberta que ainda não tinha aparecido.",
        "parametro": False,
        "pessoa": True,
    },
    "conta_sumiu": {
        "rotulo": "Conta sumiu",
        "descricao": "Conta que existia e agora não existe ou deixou de ser pública.",
        "parametro": False,
        "pessoa": True,
    },
    "pico": {
        "rotulo": "Pico de publicações",
        "descricao": f"Uma conta publicou pelo menos {PICO_MINIMO} vezes em 24 horas e {PICO_VEZES} vezes acima da média dos 30 dias anteriores.",
        "parametro": False,
        "pessoa": True,
    },
    "cruzamento": {
        "rotulo": "Em comum com outro alvo",
        "descricao": "Algo citado agora que também aparece em outro alvo de organização ou ator.",
        "parametro": False,
        "pessoa": False,
    },
}

ROTULOS_DE_ENTIDADE = {
    "email": "E-mail",
    "dominio": "Domínio",
    "telegram": "Telegram",
    "fediverso": "Fediverso",
    "carteira_btc": "Carteira BTC",
    "carteira_eth": "Carteira ETH",
    "carteira_xmr": "Carteira XMR",
    "ip": "IP",
}


def normalizar(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto.lower()) if not unicodedata.combining(c))


def casa(termo: str, texto: str) -> bool:
    t = normalizar(termo).strip()
    return bool(t) and re.search(rf"(?<!\w){re.escape(t)}(?!\w)", normalizar(texto)) is not None


def _data(valor) -> datetime | None:
    if not valor:
        return None
    try:
        d = valor if isinstance(valor, datetime) else datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _item(a: Achado, texto: str, **extra) -> dict:
    return {"texto": texto[:300], "url": a.url, "fonte": a.fonte, "achado_id": a.id, **extra}


class _Contexto:
    def __init__(self, s: Session, alvo: Alvo, coleta: Coleta, novos: list[Achado]) -> None:
        self.s, self.alvo, self.coleta, self.novos = s, alvo, coleta, novos
        ids_novos = {a.id for a in novos}
        self.antigos = [a for a in s.scalars(select(Achado).where(Achado.alvo_id == alvo.id)) if a.id not in ids_novos]
        self.tem_base = (
            s.scalars(
                select(Coleta.id).where(Coleta.alvo_id == alvo.id, Coleta.coletor == coleta.coletor, Coleta.estado == EstadoDaColeta.concluida, Coleta.id != coleta.id)
            ).first()
            is not None
        )
        self._entidades_novas: list | None = None

    def entidades_novas(self) -> list[tuple]:
        """(entidade, url da prova, achado) citadas nos novos achados e nunca vistas antes no alvo."""
        if self._entidades_novas is None:
            capturas = list(self.s.scalars(select(Captura).where(Captura.alvo_id == self.alvo.id)))
            ja_vistas = {e for e, _, _ in entidades_do_alvo(self.antigos, capturas)}
            por_url = {a.url: a for a in self.novos}
            vistas_agora = set()
            lista = []
            for e, prova, _ in entidades_do_alvo(self.novos, []):
                if e in ja_vistas or e in vistas_agora:
                    continue
                vistas_agora.add(e)
                lista.append((e, prova, por_url.get(prova)))
            self._entidades_novas = lista
        return self._entidades_novas


def _palavra_chave(ctx: _Contexto, regra: RegraDeAlerta) -> tuple[str, list[dict]]:
    itens = []
    for a in ctx.novos:
        if a.tipo in ("publicacao", "resultado_de_busca") and casa(regra.parametro, f"{a.titulo}\n{a.trecho}"):
            itens.append(_item(a, a.trecho or a.titulo))
    return f"“{regra.parametro}” em {len(itens)} {'item novo' if len(itens) == 1 else 'itens novos'}", itens


def _entidade_nova(ctx: _Contexto, regra: RegraDeAlerta) -> tuple[str, list[dict]]:
    if not ctx.tem_base:
        return "", []
    itens = []
    for e, prova, a in ctx.entidades_novas():
        itens.append({"texto": f"{ROTULOS_DE_ENTIDADE.get(e.tipo, e.tipo)}: {e.valor}", "url": prova, "fonte": a.fonte if a else "", "entidade": [e.tipo, e.valor]})
    return f"{len(itens)} {'entidade nova' if len(itens) == 1 else 'entidades novas'}", itens


def _conta_nova(ctx: _Contexto, regra: RegraDeAlerta) -> tuple[str, list[dict]]:
    if not ctx.tem_base:
        return "", []
    itens = [_item(a, f"{a.fonte}: {a.titulo or a.url}") for a in ctx.novos if a.tipo == "conta"]
    contas_antigas = {(a.fonte, a.dados.get("conta")) for a in ctx.antigos if a.tipo == "publicacao"}
    vistas = set()
    for a in ctx.novos:
        chave = (a.fonte, a.dados.get("conta"))
        if a.tipo == "publicacao" and chave not in contas_antigas and chave not in vistas:
            vistas.add(chave)
            itens.append({"texto": f"{a.fonte}: {a.dados.get('conta')}", "url": a.dados.get("endereco_da_conta") or a.url, "fonte": a.fonte})
    return f"{len(itens)} {'conta nova' if len(itens) == 1 else 'contas novas'}", itens


def _conta_sumiu(ctx: _Contexto, regra: RegraDeAlerta) -> tuple[str, list[dict]]:
    resumo = ctx.coleta.resumo or {}
    itens = []
    ausentes = set(resumo.get("ausentes", []))
    for a in ctx.antigos:
        if a.tipo == "conta" and a.coletor == ctx.coleta.coletor and a.url in ausentes:
            itens.append({"texto": f"{a.fonte}: {a.titulo or a.url}", "url": a.url, "fonte": a.fonte, "vista_por_ultimo": a.ultima_vez.isoformat()})
    for c in resumo.get("contas", []):
        if c.get("existe") is False:
            antes = [a for a in ctx.antigos if a.tipo == "publicacao" and a.dados.get("rede") == c["rede"] and a.dados.get("conta") == c["conta"]]
            if antes:
                ultima = max(antes, key=lambda a: a.ultima_vez)
                itens.append({"texto": f"{ultima.fonte}: {c['conta']}", "url": ultima.dados.get("endereco_da_conta") or ultima.url, "fonte": ultima.fonte, "vista_por_ultimo": ultima.ultima_vez.isoformat()})
    # Sumiço já avisado não se repete a cada coleta; se a conta voltar e sumir de novo, avisa outra vez.
    avisado_em: dict[str, datetime] = {}
    for alerta in ctx.s.scalars(select(Alerta).where(Alerta.alvo_id == ctx.alvo.id, Alerta.tipo == "conta_sumiu")):
        for i in alerta.itens:
            avisado_em[i["url"]] = max(avisado_em.get(i["url"], _data(alerta.criado_em)), _data(alerta.criado_em))
    itens = [i for i in itens if i["url"] not in avisado_em or avisado_em[i["url"]] < _data(i["vista_por_ultimo"])]
    return f"{len(itens)} {'conta sumiu' if len(itens) == 1 else 'contas sumiram'}", itens


def _pico(ctx: _Contexto, regra: RegraDeAlerta) -> tuple[str, list[dict]]:
    if not ctx.tem_base:
        return "", []
    fim = agora()
    inicio = fim - timedelta(hours=24)
    recentes = defaultdict(list)
    for a in ctx.novos:
        quando = _data(a.dados.get("publicada_em")) if a.tipo == "publicacao" else None
        if quando and inicio <= quando <= fim:
            recentes[(a.fonte, a.dados.get("conta"))].append(a)
    itens = []
    for (fonte, conta), pubs in recentes.items():
        antes = 0
        for a in ctx.antigos:
            quando = _data(a.dados.get("publicada_em")) if a.tipo == "publicacao" else None
            if a.fonte == fonte and a.dados.get("conta") == conta and quando and inicio - timedelta(days=30) <= quando < inicio:
                antes += 1
        media = antes / 30
        if len(pubs) >= PICO_MINIMO and len(pubs) >= PICO_VEZES * media:
            itens.append({"texto": f"{fonte} {conta}: {len(pubs)} publicações em 24 horas (média de {media:.1f} por dia antes)", "url": pubs[0].dados.get("endereco_da_conta") or pubs[0].url, "fonte": fonte})
    return f"Pico em {len(itens)} {'conta' if len(itens) == 1 else 'contas'}", itens


def _cruzamento(ctx: _Contexto, regra: RegraDeAlerta) -> tuple[str, list[dict]]:
    novas = ctx.entidades_novas()
    if not novas:
        return "", []
    procuradas = {e for e, _, _ in novas}
    onde = defaultdict(set)
    for outro in ctx.s.scalars(select(Alvo).where(Alvo.id != ctx.alvo.id, Alvo.modo != Modo.pessoa)):
        achados = list(ctx.s.scalars(select(Achado).where(Achado.alvo_id == outro.id)))
        capturas = list(ctx.s.scalars(select(Captura).where(Captura.alvo_id == outro.id)))
        for e, _, _ in entidades_do_alvo(achados, capturas):
            if e in procuradas:
                onde[e].add(outro.nome)
    itens = []
    for e, prova, a in novas:
        if e in onde:
            itens.append({"texto": f"{ROTULOS_DE_ENTIDADE.get(e.tipo, e.tipo)}: {e.valor}, também em {', '.join(sorted(onde[e]))}", "url": prova, "fonte": a.fonte if a else "", "outros_alvos": sorted(onde[e])})
    return f"{len(itens)} em comum com outros alvos", itens


AVALIADORES = {
    "palavra_chave": _palavra_chave,
    "entidade_nova": _entidade_nova,
    "conta_nova": _conta_nova,
    "conta_sumiu": _conta_sumiu,
    "pico": _pico,
    "cruzamento": _cruzamento,
}


def avaliar(s: Session, alvo: Alvo, coleta: Coleta, novos: list[Achado]) -> list[Alerta]:
    regras = list(s.scalars(select(RegraDeAlerta).where(RegraDeAlerta.alvo_id == alvo.id).order_by(RegraDeAlerta.id)))
    if not regras:
        return []
    ctx = _Contexto(s, alvo, coleta, novos)
    disparados = []
    for regra in regras:
        tipo = TIPOS.get(regra.tipo)
        if not tipo or (alvo.modo == Modo.pessoa and not tipo["pessoa"]):
            continue
        titulo, itens = AVALIADORES[regra.tipo](ctx, regra)
        if not itens:
            continue
        alerta = Alerta(alvo_id=alvo.id, regra_id=regra.id, coleta_id=coleta.id, tipo=regra.tipo, titulo=titulo[:300], itens=itens[:MAXIMO_DE_ITENS], total=len(itens))
        s.add(alerta)
        s.flush()
        disparados.append(alerta)
    return disparados
