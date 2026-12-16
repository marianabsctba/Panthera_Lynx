import asyncio
import re
from dataclasses import dataclass

import httpx

from .http import Bloqueado, ClienteDeColeta
from .sites import SITES, Site


@dataclass
class Checagem:
    site: Site
    apelido: str
    resultado: str  # encontrado, ausente, incerto, invalido
    status: int | None = None
    motivo: str = ""


def interpretar(site: Site, status: int, texto: str) -> str:
    if site.regra == "status":
        if status == 200:
            return "encontrado"
        if status in (404, 410):
            return "ausente"
        return "incerto"
    if status in (404, 410):
        return "ausente"
    if status != 200:
        return "incerto"
    if site.regra == "texto_ausente":
        return "ausente" if site.texto in texto else "encontrado"
    if site.regra == "texto_presente":
        return "encontrado" if site.texto in texto else "ausente"
    raise ValueError(f"Regra desconhecida: {site.regra}")


async def checar(cliente: ClienteDeColeta, site: Site, apelido: str) -> Checagem:
    if not re.match(site.padrao, apelido):
        return Checagem(site, apelido, "invalido", motivo="apelido fora do formato aceito pelo site")
    try:
        r = await cliente.get(site.endereco_da_sonda(apelido))
    except Bloqueado:
        return Checagem(site, apelido, "incerto", motivo="o site pediu pra parar")
    except httpx.HTTPError as e:
        return Checagem(site, apelido, "incerto", motivo=type(e).__name__)
    resultado = interpretar(site, r.status, r.texto)
    motivo = "" if resultado != "incerto" else f"resposta {r.status}"
    return Checagem(site, apelido, resultado, r.status, motivo)


async def checar_todos(cliente: ClienteDeColeta, apelidos: list[str], sites: list[Site] | None = None) -> list[Checagem]:
    return await asyncio.gather(*(checar(cliente, s, a) for a in apelidos for s in (SITES if sites is None else sites)))
