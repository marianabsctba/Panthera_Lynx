"""Publicações em redes que mostram tudo sem login.

- Telegram: a prévia pública dos canais (t.me/s/canal). Grupos e canais privados não aparecem ali.
- Mastodon: o RSS do perfil (instancia/@usuario.rss), que só traz o que é público.
- Bluesky: o RSS do perfil (bsky.app/profile/handle/rss).

Nenhuma dessas leituras usa chave, login ou conta.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from defusedxml import ElementTree

from .http import Bloqueado, ClienteDeColeta

PAGINAS_DO_TELEGRAM = 3
MAXIMO_POR_CONTA = 60

TELEGRAM_VALIDO = re.compile(r"^[A-Za-z][A-Za-z0-9_]{4,31}$")
USUARIO_VALIDO = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
HOST_VALIDO = re.compile(r"^[a-z0-9.-]+\.[a-z]{2,}$")


@dataclass(frozen=True)
class Conta:
    rede: str  # telegram, mastodon, bluesky
    nome: str  # canal, usuario@instancia ou handle
    origem: str  # endereco (informado no cadastro) ou apelido (deduzido)

    @property
    def endereco(self) -> str:
        if self.rede == "telegram":
            return f"https://t.me/{self.nome}"
        if self.rede == "mastodon":
            usuario, instancia = self.nome.split("@", 1)
            return f"https://{instancia}/@{usuario}"
        return f"https://bsky.app/profile/{self.nome}"


@dataclass
class Publicacao:
    conta: Conta
    url: str
    autor: str
    texto: str
    publicada_em: str | None
    midias: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)


@dataclass
class Leitura:
    conta: Conta
    publicacoes: list[Publicacao] = field(default_factory=list)
    existe: bool = True
    aviso: str = ""


def contas_do_alvo(ident: dict) -> list[Conta]:
    """Endereços informados valem como estão. Apelidos viram tentativas nas instâncias mais comuns."""
    contas: list[Conta] = []
    for e in ident.get("enderecos", []):
        partes = urlsplit(e if "://" in e else f"https://{e}")
        host = (partes.hostname or "").lower()
        caminho = [p for p in partes.path.split("/") if p]
        if host in ("t.me", "telegram.me") and caminho:
            canal = caminho[1] if caminho[0] == "s" and len(caminho) > 1 else caminho[0]
            if TELEGRAM_VALIDO.match(canal):
                contas.append(Conta("telegram", canal, "endereco"))
        elif host == "bsky.app" and len(caminho) >= 2 and caminho[0] == "profile":
            contas.append(Conta("bluesky", caminho[1].lower(), "endereco"))
        elif caminho and caminho[0].startswith("@") and HOST_VALIDO.match(host):
            usuario = caminho[0][1:]
            if USUARIO_VALIDO.match(usuario):
                contas.append(Conta("mastodon", f"{usuario}@{host}", "endereco"))
    for a in ident.get("apelidos", []):
        if TELEGRAM_VALIDO.match(a):
            contas.append(Conta("telegram", a, "apelido"))
        if USUARIO_VALIDO.match(a):
            contas.append(Conta("mastodon", f"{a}@mastodon.social", "apelido"))
            contas.append(Conta("bluesky", f"{a.lower()}.bsky.social", "apelido"))
    unicas: dict[tuple[str, str], Conta] = {}
    for c in contas:
        # Se a mesma conta veio do cadastro e do apelido, vale a do cadastro.
        chave = (c.rede, c.nome.lower())
        if chave not in unicas or c.origem == "endereco":
            unicas[chave] = c
    return list(unicas.values())


def _texto_de_html(html: str) -> str:
    sopa = BeautifulSoup(html, "html.parser")
    for br in sopa.find_all("br"):
        br.replace_with("\n")
    for p in sopa.find_all("p"):
        p.append("\n")
    return re.sub(r"\n{3,}", "\n\n", sopa.get_text()).strip()


def _iso(d: datetime | None) -> str | None:
    if d is None:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).isoformat()


# Telegram


def ler_pagina_do_telegram(html: str, conta: Conta) -> tuple[list[Publicacao], int | None, bool]:
    """Devolve as publicações, o id para pedir a página anterior e se o canal existe e é público."""
    sopa = BeautifulSoup(html, "html.parser")
    existe = bool(sopa.select_one(".tgme_channel_info")) or bool(sopa.select(".tgme_widget_message[data-post]"))
    pubs = []
    ids = []
    for m in sopa.select(".tgme_widget_message[data-post]"):
        post = m["data-post"]
        try:
            ids.append(int(post.rsplit("/", 1)[1]))
        except (IndexError, ValueError):
            continue
        corpo = m.select_one(".tgme_widget_message_text")
        quando = m.select_one(".tgme_widget_message_date time[datetime]")
        autor = m.select_one(".tgme_widget_message_owner_name")
        visualizacoes = m.select_one(".tgme_widget_message_views")
        midias = []
        for f in m.select(".tgme_widget_message_photo_wrap[style]"):
            achado = re.search(r"url\('([^']+)'\)", f["style"])
            if achado:
                midias.append(achado.group(1))
        texto = _texto_de_html(str(corpo)) if corpo else ""
        if not texto and not midias:
            continue
        pubs.append(
            Publicacao(
                conta,
                f"https://t.me/{post}",
                autor.get_text(strip=True) if autor else conta.nome,
                texto,
                quando["datetime"] if quando else None,
                midias,
                {"visualizacoes": visualizacoes.get_text(strip=True)} if visualizacoes else {},
            )
        )
    anterior = min(ids) if ids else None
    return pubs, anterior, existe


async def ler_telegram(cliente: ClienteDeColeta, conta: Conta) -> Leitura:
    leitura = Leitura(conta)
    antes: int | None = None
    for _ in range(PAGINAS_DO_TELEGRAM):
        url = f"https://t.me/s/{conta.nome}" + (f"?before={antes}" if antes else "")
        r = await cliente.get(url)
        if r.status != 200:
            leitura.aviso = f"resposta {r.status}"
            break
        # Canal inexistente ou privado: o Telegram redireciona da prévia para a página comum.
        if "/s/" not in r.url_final:
            leitura.existe = False
            break
        pubs, anterior, existe = ler_pagina_do_telegram(r.texto, conta)
        if not existe:
            leitura.existe = False
            break
        leitura.publicacoes += pubs
        if not anterior or anterior <= 1 or len(leitura.publicacoes) >= MAXIMO_POR_CONTA:
            break
        antes = anterior
    return leitura


# RSS (Mastodon e Bluesky)


def ler_rss(xml: str, conta: Conta) -> list[Publicacao]:
    raiz = ElementTree.fromstring(xml.encode())
    midia = "{http://search.yahoo.com/mrss/}content"
    pubs = []
    for item in raiz.iter("item"):
        link = (item.findtext("link") or item.findtext("guid") or "").strip()
        if not link.startswith(("https://", "http://")):
            continue
        descricao = item.findtext("description") or ""
        data = item.findtext("pubDate")
        try:
            quando = _iso(parsedate_to_datetime(data)) if data else None
        except (TypeError, ValueError):
            quando = None
        pubs.append(
            Publicacao(
                conta,
                link,
                conta.nome,
                _texto_de_html(descricao),
                quando,
                [m.get("url") for m in item.iter(midia) if m.get("url")],
            )
        )
    return pubs


async def _ler_por_rss(cliente: ClienteDeColeta, conta: Conta, url: str) -> Leitura:
    leitura = Leitura(conta)
    r = await cliente.get(url)
    if r.status in (404, 410):
        leitura.existe = False
        return leitura
    if r.status != 200:
        leitura.aviso = f"resposta {r.status}"
        return leitura
    try:
        leitura.publicacoes = ler_rss(r.texto, conta)
    except ElementTree.ParseError:
        leitura.aviso = "o feed não é um RSS válido"
    return leitura


async def ler_mastodon(cliente: ClienteDeColeta, conta: Conta) -> Leitura:
    usuario, instancia = conta.nome.split("@", 1)
    return await _ler_por_rss(cliente, conta, f"https://{instancia}/@{usuario}.rss")


async def ler_bluesky(cliente: ClienteDeColeta, conta: Conta) -> Leitura:
    return await _ler_por_rss(cliente, conta, f"https://bsky.app/profile/{conta.nome}/rss")


LEITORES = {"telegram": ler_telegram, "mastodon": ler_mastodon, "bluesky": ler_bluesky}
REDES = {"telegram": "Telegram", "mastodon": "Mastodon", "bluesky": "Bluesky"}


async def ler(cliente: ClienteDeColeta, conta: Conta) -> Leitura:
    try:
        leitura = await LEITORES[conta.rede](cliente, conta)
    except Bloqueado:
        return Leitura(conta, aviso="o site pediu pra parar")
    except Exception as e:  # noqa: BLE001 - uma conta com problema não derruba as outras
        return Leitura(conta, aviso=type(e).__name__)
    leitura.publicacoes = leitura.publicacoes[:MAXIMO_POR_CONTA]
    return leitura
