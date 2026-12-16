"""Confere a lista de sites contra os sites de verdade.

python -m lynx_api.coleta.autoteste

Para cada site: a conta de exemplo precisa aparecer como encontrada, e um apelido aleatório como ausente.
"""

import asyncio
import secrets
import sys

from .apelidos import checar
from .http import ClienteDeColeta
from .sites import SITES


async def principal() -> int:
    inexistente = "lx" + secrets.token_hex(6)
    falhas = 0
    async with ClienteDeColeta(concorrencia=6) as cliente:
        pares = await asyncio.gather(*(asyncio.gather(checar(cliente, s, s.exemplo), checar(cliente, s, inexistente)) for s in SITES))
    for existe, nao_existe in pares:
        ok = existe.resultado == "encontrado" and nao_existe.resultado == "ausente"
        falhas += not ok
        marca = "ok   " if ok else "FALHA"
        print(f"{marca} {existe.site.nome:28} exemplo={existe.resultado}({existe.status}) aleatorio={nao_existe.resultado}({nao_existe.status}) {existe.motivo or nao_existe.motivo}")
    print(f"\n{len(SITES) - falhas} de {len(SITES)} sites conferem.")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(principal()))
