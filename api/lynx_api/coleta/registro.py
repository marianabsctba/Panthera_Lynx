"""Os coletores disponíveis e como cada um vira achados."""

import hashlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from ..modelos import Alvo, Modo
from .apelidos import checar_todos
from .buscador import buscar, montar_consultas
from .http import ClienteDeColeta


@dataclass
class NovoAchado:
    tipo: str
    fonte: str
    url: str
    titulo: str = ""
    trecho: str = ""
    dados: dict = field(default_factory=dict)

    @property
    def hash_conteudo(self) -> str:
        return hashlib.sha256(f"{self.url}\n{self.titulo}\n{self.trecho}".encode()).hexdigest()


@dataclass
class Saida:
    achados: list[NovoAchado] = field(default_factory=list)
    resumo: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Coletor:
    nome: str
    rotulo: str
    descricao: str
    modos: frozenset[Modo]
    precisa: str  # o identificador sem o qual não roda, ou "" se o nome basta
    executar: Callable[[ClienteDeColeta, Alvo], Awaitable[Saida]]


async def _apelidos(cliente: ClienteDeColeta, alvo: Alvo) -> Saida:
    apelidos = alvo.identificadores.get("apelidos", [])
    checagens = await checar_todos(cliente, apelidos)
    saida = Saida()
    contagem: dict[str, int] = {}
    incertos = []
    for c in checagens:
        contagem[c.resultado] = contagem.get(c.resultado, 0) + 1
        if c.resultado == "encontrado":
            saida.achados.append(
                NovoAchado("conta", c.site.nome, c.site.endereco_do_perfil(c.apelido), f"@{c.apelido} em {c.site.nome}", dados={"apelido": c.apelido, "categoria": c.site.categoria})
            )
        elif c.resultado == "incerto":
            incertos.append(f"{c.site.nome} ({c.motivo})")
    saida.resumo = {"checagens": len(checagens), **contagem, "incertos": incertos}
    return saida


async def _buscador(cliente: ClienteDeColeta, alvo: Alvo) -> Saida:
    consultas = montar_consultas(alvo.modo, alvo.nome, alvo.identificadores)
    busca = await buscar(cliente, consultas)
    saida = Saida()
    vistos = set()
    for r in busca.resultados:
        if r.url in vistos:
            continue
        vistos.add(r.url)
        saida.achados.append(NovoAchado("resultado_de_busca", r.buscador, r.url, r.titulo, r.trecho, {"consulta": r.consulta}))
    saida.resumo = {"consultas": len(consultas), "consultas_feitas": busca.consultas_feitas, "resultados": len(saida.achados), "descartados": busca.descartados, "avisos": busca.avisos}
    return saida


TODOS_OS_MODOS = frozenset(Modo)

COLETORES: dict[str, Coletor] = {
    c.nome: c
    for c in (
        Coletor("apelidos", "Apelidos", "Procura cada apelido em sites com perfil público.", TODOS_OS_MODOS, "apelidos", _apelidos),
        Coletor("buscador", "Buscador", "Consultas em buscador montadas pelo modo do alvo.", TODOS_OS_MODOS, "", _buscador),
    )
}
