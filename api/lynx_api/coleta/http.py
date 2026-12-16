"""Cliente HTTP dos coletores: devagar por domínio, com limite de tamanho e sem insistir em quem bloqueia."""

import asyncio
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

# Identifica a ferramenta. Não se passa por navegador de ninguém.
AGENTE = "Mozilla/5.0 (compatible; PantheraLynx/0.2; pesquisa de defesa em fonte aberta)"

TAMANHO_MAXIMO = 2 * 1024 * 1024
INTERVALO_PADRAO = 1.0
# Buscadores toleram bem menos: uma consulta a cada poucos segundos.
INTERVALOS = {"html.duckduckgo.com": 4.0, "www.bing.com": 4.0}


@dataclass
class Resposta:
    url: str
    status: int
    texto: str
    url_final: str


class Bloqueado(Exception):
    """O site pediu pra parar (429, desafio anti-robô). A coleta registra e segue sem esse site."""


class ClienteDeColeta:
    def __init__(self, transporte: httpx.AsyncBaseTransport | None = None, concorrencia: int = 8, intervalos: dict[str, float] | None = None):
        self._http = httpx.AsyncClient(
            transport=transporte,
            headers={"User-Agent": AGENTE, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"},
            timeout=httpx.Timeout(15.0, connect=8.0),
            follow_redirects=True,
            max_redirects=5,
        )
        self._vagas = asyncio.Semaphore(concorrencia)
        self._intervalos = INTERVALOS if intervalos is None else intervalos
        self._ultimo: dict[str, float] = {}
        self._travas: dict[str, asyncio.Lock] = {}
        self.bloqueados: set[str] = set()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self._http.aclose()

    async def _esperar_vez(self, dominio: str) -> None:
        trava = self._travas.setdefault(dominio, asyncio.Lock())
        async with trava:
            intervalo = self._intervalos.get(dominio, INTERVALO_PADRAO)
            falta = self._ultimo.get(dominio, 0) + intervalo - time.monotonic()
            if falta > 0:
                await asyncio.sleep(falta)
            self._ultimo[dominio] = time.monotonic()

    async def pedir(self, metodo: str, url: str, **kw) -> Resposta:
        dominio = urlsplit(url).hostname or ""
        if dominio in self.bloqueados:
            raise Bloqueado(dominio)
        async with self._vagas:
            await self._esperar_vez(dominio)
            async with self._http.stream(metodo, url, **kw) as r:
                corpo = bytearray()
                async for parte in r.aiter_bytes():
                    corpo += parte
                    if len(corpo) > TAMANHO_MAXIMO:
                        break
                texto = bytes(corpo).decode(r.encoding or "utf-8", errors="replace")
                if r.status_code == 429:
                    self.bloqueados.add(dominio)
                    raise Bloqueado(dominio)
                return Resposta(url=url, status=r.status_code, texto=texto, url_final=str(r.url))

    async def pedir_com_nova_tentativa(self, metodo: str, url: str, **kw) -> Resposta:
        # Conexão que não abre costuma ser instabilidade de rede: uma tentativa a mais, depois desiste.
        try:
            return await self.pedir(metodo, url, **kw)
        except (httpx.ConnectTimeout, httpx.ConnectError):
            await asyncio.sleep(2)
            return await self.pedir(metodo, url, **kw)

    async def get(self, url: str, **kw) -> Resposta:
        return await self.pedir_com_nova_tentativa("GET", url, **kw)

    async def post(self, url: str, **kw) -> Resposta:
        return await self.pedir_com_nova_tentativa("POST", url, **kw)
