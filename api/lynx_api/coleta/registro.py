"""Os coletores disponíveis e como cada um vira achados."""

import asyncio
import hashlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from ..modelos import Alvo, Modo
from .apelidos import checar_todos
from .buscador import buscar, montar_consultas
from .http import ClienteDeColeta
from .redes import REDES, contas_do_alvo, ler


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
    precisa: tuple[str, ...]  # basta um destes identificadores; vazio se o nome basta
    executar: Callable[[ClienteDeColeta, Alvo], Awaitable[Saida]]
    # De quanto em quanto tempo roda sozinho para alvos em monitoramento contínuo (0: nunca).
    intervalo_continuo_h: int = 0

    def pode_rodar(self, alvo: Alvo) -> bool:
        return alvo.modo in self.modos and (not self.precisa or any(alvo.identificadores.get(p) for p in self.precisa))


async def _apelidos(cliente: ClienteDeColeta, alvo: Alvo) -> Saida:
    apelidos = alvo.identificadores.get("apelidos", [])
    checagens = await checar_todos(cliente, apelidos)
    saida = Saida()
    contagem: dict[str, int] = {}
    incertos = []
    ausentes = []
    for c in checagens:
        contagem[c.resultado] = contagem.get(c.resultado, 0) + 1
        if c.resultado == "encontrado":
            saida.achados.append(
                NovoAchado("conta", c.site.nome, c.site.endereco_do_perfil(c.apelido), f"@{c.apelido} em {c.site.nome}", dados={"apelido": c.apelido, "categoria": c.site.categoria})
            )
        elif c.resultado == "incerto":
            incertos.append(f"{c.site.nome} ({c.motivo})")
        elif c.resultado == "ausente":
            # Guardado para o alerta de conta que sumiu: só "ausente" conta, "incerto" não.
            ausentes.append(c.site.endereco_do_perfil(c.apelido))
    saida.resumo = {"checagens": len(checagens), **contagem, "incertos": incertos, "ausentes": ausentes}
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


async def _redes_abertas(cliente: ClienteDeColeta, alvo: Alvo) -> Saida:
    contas = contas_do_alvo(alvo.identificadores)
    leituras = await asyncio.gather(*(ler(cliente, c) for c in contas))
    saida = Saida()
    resumo_contas = []
    for leitura in leituras:
        c = leitura.conta
        resumo_contas.append({"rede": c.rede, "conta": c.nome, "origem": c.origem, "existe": leitura.existe, "publicacoes": len(leitura.publicacoes), "aviso": leitura.aviso})
        for p in leitura.publicacoes:
            saida.achados.append(
                NovoAchado(
                    "publicacao",
                    REDES[c.rede],
                    p.url,
                    p.autor,
                    p.texto,
                    {"rede": c.rede, "conta": c.nome, "origem": c.origem, "endereco_da_conta": c.endereco, "publicada_em": p.publicada_em, "midias": p.midias[:10], **p.extra},
                )
            )
    avisos = [f"{REDES[r['rede']]} {r['conta']}: {r['aviso']}" for r in resumo_contas if r["aviso"]]
    saida.resumo = {"contas": resumo_contas, "publicacoes": len(saida.achados), "avisos": avisos}
    return saida


TODOS_OS_MODOS = frozenset(Modo)

COLETORES: dict[str, Coletor] = {
    c.nome: c
    for c in (
        Coletor("apelidos", "Apelidos", "Procura cada apelido em sites com perfil público.", TODOS_OS_MODOS, ("apelidos",), _apelidos, intervalo_continuo_h=24 * 7),
        Coletor("buscador", "Buscador", "Consultas em buscador montadas pelo modo do alvo.", TODOS_OS_MODOS, (), _buscador, intervalo_continuo_h=24),
        Coletor(
            "redes_abertas",
            "Redes abertas",
            "Publicações no Telegram (canais públicos), Mastodon e Bluesky, pelos endereços do cadastro e pelos apelidos.",
            TODOS_OS_MODOS,
            ("enderecos", "apelidos"),
            _redes_abertas,
            intervalo_continuo_h=6,
        ),
    )
}
