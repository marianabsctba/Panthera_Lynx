"""Os dados de um relatório: o que a console mostra, numa estrutura só.

O hash dos dados é calculado sobre o JSON canônico do conteúdo, sem o cabeçalho de quem gerou
e quando. Gerar de novo sem nada mudar no alvo dá o mesmo hash, e o mesmo valor aparece no PDF,
no JSON e no pacote CSV. Abrir a ficha conta como mudança: a consulta entra no histórico.
"""

import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import arquivos
from ..analise import grafo, linha_do_tempo
from ..auditoria import conferir as conferir_auditoria
from ..modelos import Achado, Alerta, Alvo, Captura, Coleta, Modo, Operador, RegistroDeAuditoria, RegraDeAlerta, agora
from ..rotas.capturas import manifesto

VERSAO = "0.7.0"

MODOS = {"pessoa": "Pessoa", "organizacao": "Organização", "ator": "Ator de ameaça"}
BASES_LEGAIS = {
    "consentimento": "Consentimento (LGPD, art. 7, I)",
    "obrigacao_legal": "Obrigação legal (LGPD, art. 7, II)",
    "exercicio_de_direitos": "Exercício regular de direitos (LGPD, art. 7, VI)",
    "legitimo_interesse": "Legítimo interesse (LGPD, art. 7, IX)",
    "prevencao_a_fraude": "Prevenção à fraude (LGPD, art. 11, II, g)",
}


def _iso(d: datetime | None) -> str | None:
    if d is None:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).isoformat()


def hash_dos_dados(conteudo: dict) -> str:
    return hashlib.sha256(json.dumps(conteudo, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode()).hexdigest()


def montar(s: Session, alvo: Alvo, operador: Operador) -> dict:
    achados = list(s.scalars(select(Achado).where(Achado.alvo_id == alvo.id).order_by(Achado.id)))
    capturas = list(s.scalars(select(Captura).where(Captura.alvo_id == alvo.id).order_by(Captura.id)))
    coletas = list(s.scalars(select(Coleta).where(Coleta.alvo_id == alvo.id).order_by(Coleta.id)))
    alertas = list(s.scalars(select(Alerta).where(Alerta.alvo_id == alvo.id).order_by(Alerta.id)))
    regras = list(s.scalars(select(RegraDeAlerta).where(RegraDeAlerta.alvo_id == alvo.id).order_by(RegraDeAlerta.id)))
    registros = list(s.scalars(select(RegistroDeAuditoria).where(RegistroDeAuditoria.alvo_id == alvo.id).order_by(RegistroDeAuditoria.id)))
    criador = s.get(Operador, alvo.criado_por)

    outros = {}
    if alvo.modo != Modo.pessoa:
        for o in s.scalars(select(Alvo).where(Alvo.id != alvo.id, Alvo.modo != Modo.pessoa)):
            oa = list(s.scalars(select(Achado).where(Achado.alvo_id == o.id)))
            oc = list(s.scalars(select(Captura).where(Captura.alvo_id == o.id)))
            outros[o.id] = (o.nome, grafo.ids_para_cruzar(o, oa, oc))
    g = grafo.montar(alvo, achados, capturas, outros)
    eventos = linha_do_tempo.eventos(achados, capturas)
    padrao = linha_do_tempo.padrao_de_horario(alvo, eventos)
    padrao.pop("horarios", None)

    lista_capturas = []
    for c in capturas:
        imagem_ok = arquivos.sha_do_arquivo(arquivos.caminho(c.alvo_id, c.imagem_sha256, "png")) == c.imagem_sha256
        html_ok = arquivos.sha_do_arquivo(arquivos.caminho(c.alvo_id, c.html_sha256, "html")) == c.html_sha256
        lista_capturas.append(
            {
                "id": c.id,
                "url": c.url,
                "titulo": c.titulo,
                "nota": c.nota,
                "texto_selecionado": c.texto_selecionado,
                "operador": c.operador_nome,
                "capturada_em": _iso(c.capturada_em),
                "recebida_em": _iso(c.recebida_em),
                "imagem_sha256": c.imagem_sha256,
                "html_sha256": c.html_sha256,
                "hash_manifesto": c.hash_manifesto,
                "conferencia": {"imagem": imagem_ok, "html": html_ok, "manifesto": manifesto(c) == c.hash_manifesto},
            }
        )

    conteudo = {
        "alvo": {
            "id": alvo.id,
            "nome": alvo.nome,
            "modo": alvo.modo.value,
            "modo_rotulo": MODOS[alvo.modo.value],
            "identificadores": alvo.identificadores,
            "finalidade": alvo.finalidade,
            "base_legal": alvo.base_legal.value,
            "base_legal_rotulo": BASES_LEGAIS[alvo.base_legal.value],
            "evidencia_base_legal": alvo.evidencia_base_legal,
            "monitoramento_continuo": alvo.monitoramento_continuo,
            "retencao_dias": alvo.retencao_dias,
            "criado_por": criador.nome if criador else "",
            "criado_em": _iso(alvo.criado_em),
            "expira_em": _iso(alvo.expira_em),
        },
        "coletas": [
            {"id": c.id, "coletor": c.coletor, "estado": c.estado.value, "automatica": c.pedida_por is None, "pedida_em": _iso(c.pedida_em), "terminada_em": _iso(c.terminada_em), "resumo": c.resumo, "erro": c.erro}
            for c in coletas
        ],
        "achados": [
            {
                "id": a.id,
                "coletor": a.coletor,
                "tipo": a.tipo,
                "fonte": a.fonte,
                "url": a.url,
                "titulo": a.titulo,
                "trecho": a.trecho,
                "dados": a.dados,
                "hash_conteudo": a.hash_conteudo,
                "primeira_vez": _iso(a.primeira_vez),
                "ultima_vez": _iso(a.ultima_vez),
            }
            for a in achados
        ],
        "linha_do_tempo": eventos,
        "padrao_de_horario": padrao,
        "grafo": g,
        "capturas": lista_capturas,
        "regras": [{"tipo": r.tipo, "parametro": r.parametro, "criada_em": _iso(r.criada_em)} for r in regras],
        "alertas": [
            {"id": a.id, "tipo": a.tipo, "titulo": a.titulo, "itens": a.itens, "total": a.total, "criado_em": _iso(a.criado_em), "lido_em": _iso(a.lido_em), "lido_por": a.lido_por}
            for a in alertas
        ],
        "auditoria": [
            {"id": r.id, "quando": _iso(r.quando), "operador": r.operador_nome, "acao": r.acao, "detalhe": r.detalhe, "hash": r.hash}
            for r in registros
            # O próprio ato de gerar relatório não entra: senão o conteúdo mudaria a cada geração.
            if r.acao != "relatorio.gerado"
        ],
    }
    return {
        "relatorio": {
            "versao": VERSAO,
            "gerado_em": agora().isoformat(),
            "gerado_por": operador.nome,
            "hash_dos_dados": hash_dos_dados(conteudo),
            # Fica no cabeçalho, fora do hash: a corrente cresce com qualquer ação em qualquer alvo.
            "corrente_de_auditoria": conferir_auditoria(s),
        },
        **conteudo,
    }
