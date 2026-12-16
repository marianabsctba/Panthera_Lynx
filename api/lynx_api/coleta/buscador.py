"""Consultas em buscador, montadas a partir do modo e dos identificadores do alvo.

Usa as páginas HTML de resultado do DuckDuckGo e, se ele pedir pra parar, as do Bing.
Se os dois bloquearem, a coleta termina com aviso: não há tentativa de contornar.

No modo Pessoa não há consultas por endereço, telefone ou documento.
"""

import base64
import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import parse_qs, quote_plus, urlsplit

from bs4 import BeautifulSoup

from ..modelos import Modo
from .http import Bloqueado, ClienteDeColeta

MAXIMO_DE_CONSULTAS = 12
REDES_COM_LOGIN = "(site:linkedin.com OR site:instagram.com OR site:facebook.com OR site:x.com OR site:tiktok.com)"


@dataclass
class Resultado:
    buscador: str
    consulta: str
    url: str
    titulo: str
    trecho: str


@dataclass
class Busca:
    resultados: list[Resultado] = field(default_factory=list)
    consultas_feitas: int = 0
    descartados: int = 0
    avisos: list[str] = field(default_factory=list)


def _aspas(texto: str) -> str:
    return '"' + texto.replace('"', "") + '"'


def montar_consultas(modo: Modo, nome: str, ident: dict) -> list[str]:
    apelidos = ident.get("apelidos", [])[:3]
    dominios = ident.get("dominios", [])[:3]
    emails = ident.get("emails", [])[:3]
    n = _aspas(nome)
    c: list[str] = []
    if modo == Modo.pessoa:
        c += [f"{n} site:linkedin.com/in", f"{n} {REDES_COM_LOGIN}", f"{n} filetype:pdf"]
        c += [_aspas(a) for a in apelidos]
        c += [_aspas(e) for e in emails]
    elif modo == Modo.organizacao:
        c += [f"{n} site:linkedin.com/in", f"{n} (golpe OR fraude OR vazamento OR \"data breach\")"]
        for d in dominios:
            c += [
                f"site:{d} (filetype:pdf OR filetype:docx OR filetype:xlsx)",
                f"\"@{d}\" -site:{d}",
                f"site:pastebin.com \"{d}\"",
            ]
        c += [_aspas(a) for a in apelidos]
    else:
        alvos = apelidos or [nome]
        for a in alvos:
            q = _aspas(a)
            c += [f"{q} (site:t.me OR site:telegram.me)", f"{q} (ransomware OR leak OR vazamento OR breach)", f"{q} site:github.com", f"{q} (forum OR fórum)"]
        for d in dominios:
            c += [f"\"{d}\" (ransomware OR leak OR vazamento)"]
    vistas: list[str] = []
    for q in c:
        if q not in vistas:
            vistas.append(q)
    return vistas[:MAXIMO_DE_CONSULTAS]


def ler_duckduckgo(html: str, consulta: str) -> list[Resultado]:
    sopa = BeautifulSoup(html, "html.parser")
    saida = []
    for bloco in sopa.select("div.result"):
        a = bloco.select_one("a.result__a")
        if not a or not a.get("href"):
            continue
        href = a["href"]
        # Links que passam pelo redirecionador do próprio DuckDuckGo trazem o destino em uddg.
        if "duckduckgo.com/l/" in href:
            href = parse_qs(urlsplit(href).query).get("uddg", [href])[0]
        if href.startswith("//"):
            href = "https:" + href
        trecho = bloco.select_one(".result__snippet")
        saida.append(Resultado("DuckDuckGo", consulta, href, a.get_text(" ", strip=True), trecho.get_text(" ", strip=True) if trecho else ""))
    return saida


def _destino_do_bing(href: str) -> str:
    if "bing.com/ck/a" not in href:
        return href
    u = parse_qs(urlsplit(href).query).get("u", [""])[0]
    if not u.startswith("a1"):
        return href
    codigo = u[2:]
    try:
        return base64.urlsafe_b64decode(codigo + "=" * (-len(codigo) % 4)).decode()
    except ValueError:
        return href


def ler_bing(html: str, consulta: str) -> list[Resultado]:
    sopa = BeautifulSoup(html, "html.parser")
    saida = []
    for bloco in sopa.select("li.b_algo"):
        a = bloco.select_one("h2 a")
        if not a or not a.get("href"):
            continue
        trecho = bloco.select_one(".b_caption p") or bloco.select_one("p")
        saida.append(Resultado("Bing", consulta, _destino_do_bing(a["href"]), a.get_text(" ", strip=True), trecho.get_text(" ", strip=True) if trecho else ""))
    return saida


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def _host_bate(host: str, dominio: str) -> bool:
    dominio = dominio.lower().split("/")[0]
    return host == dominio or host.endswith("." + dominio)


def condiz(consulta: str, r: Resultado) -> bool:
    """Buscador às vezes ignora operadores e devolve qualquer coisa. Só fica o que respeita a consulta."""
    host = (urlsplit(r.url).hostname or "").lower()
    positivos = re.findall(r"(?<![-\w])site:(\S+?)\)?(?=\s|$)", consulta)
    negativos = re.findall(r"-site:(\S+?)\)?(?=\s|$)", consulta)
    if positivos and not any(_host_bate(host, d) for d in positivos):
        return False
    if any(_host_bate(host, d) for d in negativos):
        return False
    termos = [t for t in re.findall(r'"([^"]+)"', consulta) if t]
    if termos:
        texto = _sem_acento(f"{r.titulo} {r.trecho} {r.url}")
        if not any(_sem_acento(t) in texto for t in termos):
            return False
    return True


def _pediu_verificacao(html: str) -> bool:
    baixo = html.lower()
    return any(p in baixo for p in ("anomaly-modal", "captcha", "unusual traffic", "are you a robot"))


async def _duckduckgo(cliente: ClienteDeColeta, consulta: str) -> list[Resultado]:
    r = await cliente.post("https://html.duckduckgo.com/html/", data={"q": consulta, "kl": "br-pt"})
    if r.status != 200 or _pediu_verificacao(r.texto):
        cliente.bloqueados.add("html.duckduckgo.com")
        raise Bloqueado("html.duckduckgo.com")
    return ler_duckduckgo(r.texto, consulta)


async def _bing(cliente: ClienteDeColeta, consulta: str) -> list[Resultado]:
    r = await cliente.get(f"https://www.bing.com/search?q={quote_plus(consulta)}&setlang=pt-br")
    if r.status != 200 or _pediu_verificacao(r.texto):
        cliente.bloqueados.add("www.bing.com")
        raise Bloqueado("www.bing.com")
    return ler_bing(r.texto, consulta)


async def buscar(cliente: ClienteDeColeta, consultas: list[str]) -> Busca:
    busca = Busca()
    for consulta in consultas:
        for motor, nome in ((_duckduckgo, "DuckDuckGo"), (_bing, "Bing")):
            try:
                brutos = await motor(cliente, consulta)
                bons = [r for r in brutos if condiz(consulta, r)]
                busca.descartados += len(brutos) - len(bons)
                busca.resultados += bons
                busca.consultas_feitas += 1
                break
            except Bloqueado:
                aviso = f"{nome} pediu pra parar"
                if aviso not in busca.avisos:
                    busca.avisos.append(aviso)
            except Exception as e:  # noqa: BLE001 - uma consulta com problema não derruba as outras
                busca.avisos.append(f"{nome}: {type(e).__name__}")
        else:
            if len(cliente.bloqueados & {"html.duckduckgo.com", "www.bing.com"}) == 2:
                busca.avisos.append("Os dois buscadores bloquearam: consultas restantes não foram feitas.")
                break
    return busca
