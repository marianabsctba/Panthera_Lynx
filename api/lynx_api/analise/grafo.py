"""Grafo de vínculos do alvo.

Toda ligação carrega as provas: os endereços onde o vínculo foi visto. Nada entra no grafo
sem pelo menos uma prova, e a tela mostra as provas de cada ligação.

Por modo:
- pessoa: só o alvo, os identificadores do cadastro e as contas da própria pessoa. Nada do que
  aparece no texto das publicações (contas citadas, e-mails, domínios) entra, para não montar
  lista de contatos de ninguém. Também não cruza com outros alvos.
- organização e ator: entram as entidades citadas nas publicações, nos resultados de busca e nas
  capturas, e o cruzamento com outros alvos de organização ou ator que citam a mesma coisa.
"""

from collections import defaultdict
from urllib.parse import urlsplit

from ..coleta.redes import REDES, contas_do_alvo
from .entidades import Entidade, dominio_registravel, extrair
from ..modelos import Achado, Alvo, Captura, Modo

MAXIMO_DE_NOS = 400
MAXIMO_DE_PROVAS = 20

ROTULOS = {
    "alvo": "Alvo",
    "apelido": "Apelido",
    "email": "E-mail",
    "dominio": "Domínio",
    "endereco": "Endereço",
    "conta": "Conta",
    "carteira_btc": "Carteira BTC",
    "carteira_eth": "Carteira ETH",
    "carteira_xmr": "Carteira XMR",
    "ip": "IP",
}


def _id_da_entidade(e: Entidade) -> tuple[str, str, str]:
    """Contas citadas viram o mesmo nó da conta, para a citação encontrar a conta coletada."""
    if e.tipo == "telegram":
        url = f"https://t.me/{e.valor}"
        return f"conta:{url.lower()}", "conta", f"Telegram {e.valor}"
    if e.tipo == "fediverso":
        usuario, host = e.valor.split("@", 1)
        url = f"https://{host}/@{usuario}"
        return f"conta:{url.lower()}", "conta", f"@{e.valor}"
    return f"{e.tipo}:{e.valor}", e.tipo, e.valor


class _Montagem:
    def __init__(self) -> None:
        self.nos: dict[str, dict] = {}
        self.arestas: dict[tuple[str, str, str], dict] = {}

    def no(self, id_: str, tipo: str, rotulo: str, **extra) -> str:
        n = self.nos.setdefault(id_, {"id": id_, "tipo": tipo, "rotulo": rotulo, "origem": set(), **extra})
        for k, v in extra.items():
            n.setdefault(k, v)
        return id_

    def ligar(self, de: str, para: str, relacao: str, prova: str | None) -> None:
        if de == para:
            return
        # Conta que já veio no cadastro não ganha segunda seta: a prova da coleta entra na mesma ligação.
        if relacao != "cadastro" and (de, para, "cadastro") in self.arestas:
            relacao = "cadastro"
        a = self.arestas.setdefault((de, para, relacao), {"de": de, "para": para, "relacao": relacao, "provas": []})
        if prova and prova not in a["provas"] and len(a["provas"]) < MAXIMO_DE_PROVAS:
            a["provas"].append(prova)
        a["peso"] = a.get("peso", 0) + 1


def _conta_de_publicacao(m: _Montagem, a: Achado, raiz: str) -> str:
    endereco = a.dados.get("endereco_da_conta") or a.url
    id_ = m.no(f"conta:{endereco.lower()}", "conta", f"{a.fonte} {a.dados.get('conta', '')}".strip(), url=endereco, rede=a.fonte)
    m.nos[id_]["coletada"] = True
    m.ligar(raiz, id_, "pelo apelido" if a.dados.get("origem") == "apelido" else "conta do alvo", endereco)
    return id_


def entidades_do_alvo(achados: list[Achado], capturas: list[Captura]) -> list[tuple[Entidade, str, str]]:
    """(entidade, url da prova, de onde saiu) de tudo o que tem texto."""
    saida = []
    for a in achados:
        if a.tipo == "conta":
            continue
        # Em publicação, o título é o nome da própria conta: só o conteúdo conta como citação.
        texto = a.trecho if a.tipo == "publicacao" else f"{a.titulo}\n{a.trecho}"
        for e in extrair(texto):
            saida.append((e, a.url, a.tipo))
    for c in capturas:
        for e in extrair(f"{c.titulo}\n{c.nota}\n{c.texto_selecionado}"):
            saida.append((e, c.url, "captura"))
    return saida


def montar(alvo: Alvo, achados: list[Achado], capturas: list[Captura], outros: dict[int, tuple[str, set[str]]] | None = None) -> dict:
    """outros: {alvo_id: (nome, ids de nós)} de outros alvos de organização ou ator, para o cruzamento."""
    m = _Montagem()
    raiz = m.no(f"alvo:{alvo.id}", "alvo", alvo.nome)
    m.nos[raiz]["origem"].add("cadastro")
    ident = alvo.identificadores or {}

    apelidos = {}
    for ap in ident.get("apelidos", []):
        apelidos[ap.lower()] = m.no(f"apelido:{ap.lower()}", "apelido", ap)
        m.ligar(raiz, apelidos[ap.lower()], "cadastro", None)
    for d in ident.get("dominios", []):
        m.ligar(raiz, m.no(f"dominio:{dominio_registravel(d)}", "dominio", dominio_registravel(d)), "cadastro", None)
    for e in ident.get("emails", []):
        m.ligar(raiz, m.no(f"email:{e.lower()}", "email", e.lower()), "cadastro", None)
    for en in ident.get("enderecos", []):
        # Endereço de rede aberta vira a mesma conta que o coletor grava (t.me/s/canal e t.me/canal são uma coisa só).
        rede = contas_do_alvo({"enderecos": [en]})
        if rede:
            c = rede[0]
            url = c.endereco
            rotulo = f"{REDES[c.rede]} {c.nome}"
        else:
            url = en if "://" in en else f"https://{en}"
            rotulo = urlsplit(url).netloc + urlsplit(url).path
        m.ligar(raiz, m.no(f"conta:{url.lower().rstrip('/')}", "conta", rotulo, url=url), "cadastro", None)
    for n in m.nos.values():
        n["origem"].add("cadastro")

    contas_por_url: dict[str, str] = {}
    for a in achados:
        if a.tipo == "conta":
            ap = (a.dados.get("apelido") or "").lower()
            de = apelidos.get(ap, raiz)
            id_ = m.no(f"conta:{a.url.lower().rstrip('/')}", "conta", f"{a.fonte} {a.dados.get('apelido', '')}".strip(), url=a.url, rede=a.fonte)
            m.nos[id_]["coletada"] = True
            m.nos[id_]["origem"].add("coleta")
            m.ligar(de, id_, "mesmo apelido", a.url)
        elif a.tipo == "publicacao":
            id_ = _conta_de_publicacao(m, a, raiz)
            m.nos[id_]["origem"].add("coleta")
            contas_por_url[a.url] = id_

    citacoes = 0
    if alvo.modo != Modo.pessoa:
        for e, prova, onde in entidades_do_alvo(achados, capturas):
            id_, tipo, rotulo = _id_da_entidade(e)
            de = contas_por_url.get(prova, raiz)
            if id_ == de:
                continue
            m.no(id_, tipo, rotulo)
            m.nos[id_]["origem"].add("citacao")
            m.ligar(de, id_, "cita" if onde != "captura" else "captura cita", prova)
            citacoes += 1

    # Corta pelo peso se passar do limite: fica o que tem mais provas.
    if len(m.nos) > MAXIMO_DE_NOS:
        peso = defaultdict(int)
        for a in m.arestas.values():
            peso[a["para"]] += a["peso"]
            peso[a["de"]] += a["peso"]
        fixos = {i for i, n in m.nos.items() if n["origem"] & {"cadastro", "coleta"}}
        resto = sorted((i for i in m.nos if i not in fixos), key=lambda i: -peso[i])
        manter = fixos | set(resto[: max(0, MAXIMO_DE_NOS - len(fixos))])
        cortados = len(m.nos) - len(manter)
        m.nos = {i: n for i, n in m.nos.items() if i in manter}
        m.arestas = {k: a for k, a in m.arestas.items() if a["de"] in manter and a["para"] in manter}
    else:
        cortados = 0

    # Cruzamento: o mesmo nó em outros alvos de organização ou ator.
    cruzamentos = []
    if alvo.modo != Modo.pessoa and outros:
        for outro_id, (nome, ids) in outros.items():
            comuns = sorted(i for i in ids & set(m.nos) if not i.startswith("alvo:"))
            for i in comuns:
                m.nos[i].setdefault("outros_alvos", []).append({"id": outro_id, "nome": nome})
            if comuns:
                cruzamentos.append({"alvo_id": outro_id, "nome": nome, "em_comum": comuns[:50], "total": len(comuns)})

    # Ponte: entidade ligada a duas ou mais contas diferentes do alvo.
    fontes_por_no = defaultdict(set)
    for a in m.arestas.values():
        if a["de"] != raiz:
            fontes_por_no[a["para"]].add(a["de"])
    for i, fontes in fontes_por_no.items():
        if len(fontes) >= 2 and i in m.nos:
            m.nos[i]["ponte"] = len(fontes)

    nos = []
    for n in m.nos.values():
        n = dict(n, origem=sorted(n["origem"]))
        n["grau"] = sum(1 for a in m.arestas.values() if n["id"] in (a["de"], a["para"]))
        nos.append(n)
    return {
        "modo": alvo.modo.value,
        "nos": nos,
        "arestas": list(m.arestas.values()),
        "cruzamentos": sorted(cruzamentos, key=lambda c: -c["total"]),
        "citacoes": citacoes,
        "cortados": cortados,
        "regra": "Pessoa: só o cadastro e as contas da própria pessoa; nada citado nas publicações e nenhum cruzamento com outros alvos."
        if alvo.modo == Modo.pessoa
        else "",
    }


def ids_para_cruzar(alvo: Alvo, achados: list[Achado], capturas: list[Captura]) -> set[str]:
    g = montar(alvo, achados, capturas)
    return {n["id"] for n in g["nos"]}
