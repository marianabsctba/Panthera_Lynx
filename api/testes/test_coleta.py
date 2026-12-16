import asyncio
import base64

import httpx

from lynx_api.banco import FabricaDeSessao
from lynx_api.coleta.apelidos import interpretar
from lynx_api.coleta.buscador import ler_bing, ler_duckduckgo, montar_consultas
from lynx_api.coleta.http import ClienteDeColeta
from lynx_api.coleta.sites import SITES, Site
from lynx_api.modelos import Achado, Modo
from lynx_api.trabalhador import rodar_uma_vez

FINALIDADE = "Avaliar a superfície de exposição pública para o estudo de defesa."

HTML_DDG = """
<div class="result"><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexemplo.org%2Frelatorio.pdf&rut=x">Relatório</a>
<a class="result__snippet">Documento interno publicado.</a></div>
<div class="result"><a class="result__a" href="https://t.me/canal_exemplo">Canal</a><a class="result__snippet">Canal público</a></div>
"""


def _bing_href(url: str) -> str:
    return "https://www.bing.com/ck/a?!&p=x&u=a1" + base64.urlsafe_b64encode(url.encode()).decode().rstrip("=") + "&ntb=1"


HTML_BING = f"""
<li class="b_algo"><h2><a href="{_bing_href('https://exemplo.org/a')}">Página A</a></h2><div class="b_caption"><p>Trecho A</p></div></li>
"""


def test_regras_de_interpretacao():
    por_status = Site("X", "c", "https://x/{u}")
    assert interpretar(por_status, 200, "") == "encontrado"
    assert interpretar(por_status, 404, "") == "ausente"
    assert interpretar(por_status, 403, "") == "incerto"
    ausente = Site("Y", "c", "https://y/{u}", regra="texto_ausente", texto="não existe")
    assert interpretar(ausente, 200, "perfil não existe") == "ausente"
    assert interpretar(ausente, 200, "perfil ok") == "encontrado"
    presente = Site("Z", "c", "https://z/{u}", regra="texto_presente", texto="tgme_page_extra")
    assert interpretar(presente, 200, "<div class=tgme_page_extra>") == "encontrado"
    assert interpretar(presente, 200, "") == "ausente"


def test_todo_site_tem_exemplo_e_https():
    for s in SITES:
        assert s.exemplo, s.nome
        assert s.url.startswith("https://"), s.nome


def test_consultas_de_pessoa_nao_pedem_endereco_nem_documento():
    consultas = montar_consultas(Modo.pessoa, "Fulana de Tal", {"apelidos": ["fulana"], "emails": ["f@exemplo.org"]})
    texto = " ".join(consultas).lower()
    for proibido in ("endereço", "endereco", "telefone", "cpf", "rg ", "address", "phone"):
        assert proibido not in texto
    assert '"fulana"' in consultas


def test_consultas_de_organizacao_usam_dominio():
    consultas = montar_consultas(Modo.organizacao, "Exemplo SA", {"dominios": ["exemplo.org"]})
    assert any("site:exemplo.org" in c and "filetype:pdf" in c for c in consultas)
    assert any('"@exemplo.org"' in c for c in consultas)


def test_leitura_dos_buscadores():
    ddg = ler_duckduckgo(HTML_DDG, "q")
    assert [r.url for r in ddg] == ["https://exemplo.org/relatorio.pdf", "https://t.me/canal_exemplo"]
    assert ddg[0].trecho == "Documento interno publicado."
    bing = ler_bing(HTML_BING, "q")
    assert bing[0].url == "https://exemplo.org/a" and bing[0].trecho == "Trecho A"


def _transporte(bloquear_ddg=False):
    def responder(req: httpx.Request) -> httpx.Response:
        host, caminho = req.url.host, req.url.path
        if host == "github.com":
            return httpx.Response(200 if caminho == "/fulana" else 404)
        if host == "html.duckduckgo.com":
            return httpx.Response(200, text="<div class='anomaly-modal'></div>" if bloquear_ddg else HTML_DDG)
        if host == "www.bing.com":
            return httpx.Response(200, text=HTML_BING)
        return httpx.Response(404)

    return httpx.MockTransport(responder)


def _rodar(transporte):
    async def tudo():
        async with ClienteDeColeta(transporte=transporte, intervalos={}) as c:
            while await rodar_uma_vez(c):
                pass

    asyncio.run(tudo())


def _novo_alvo(logado, **extra):
    corpo = {"modo": "organizacao", "nome": "Exemplo", "finalidade": FINALIDADE, "base_legal": "legitimo_interesse", "identificadores": {"apelidos": ["fulana"], "dominios": ["exemplo.org"]}}
    corpo.update(extra)
    return logado.post("/api/alvos", json=corpo).json()["id"]


def _sem_intervalo(monkeypatch):
    monkeypatch.setattr("lynx_api.coleta.http.INTERVALO_PADRAO", 0)


def test_coleta_de_apelidos_ponta_a_ponta(logado, monkeypatch):
    _sem_intervalo(monkeypatch)
    monkeypatch.setattr("lynx_api.coleta.apelidos.SITES", [Site("GitHub", "código", "https://github.com/{u}")])
    alvo_id = _novo_alvo(logado)
    assert logado.post(f"/api/alvos/{alvo_id}/coletas", json={"coletores": ["apelidos"]}).status_code == 201
    _rodar(_transporte())
    achados = logado.get(f"/api/alvos/{alvo_id}/achados").json()
    assert [(a["fonte"], a["url"]) for a in achados] == [("GitHub", "https://github.com/fulana")]
    coleta = logado.get(f"/api/alvos/{alvo_id}/coletas").json()[0]
    assert coleta["estado"] == "concluida" and coleta["resumo"]["novos"] == 1

    # A segunda coleta não duplica: só atualiza quando foi visto.
    logado.post(f"/api/alvos/{alvo_id}/coletas", json={"coletores": ["apelidos"]})
    _rodar(_transporte())
    assert len(logado.get(f"/api/alvos/{alvo_id}/achados").json()) == 1
    assert logado.get(f"/api/alvos/{alvo_id}/coletas").json()[0]["resumo"]["vistos_de_novo"] == 1

    acoes = [r["acao"] for r in logado.get(f"/api/auditoria?alvo_id={alvo_id}").json()]
    assert acoes.count("coleta.pedida") == 2 and acoes.count("coleta.concluida") == 2
    assert logado.get("/api/auditoria/conferir").json()["integra"] is True


def test_buscador_cai_para_o_bing_quando_bloqueado(logado, monkeypatch):
    _sem_intervalo(monkeypatch)
    alvo_id = _novo_alvo(logado)
    logado.post(f"/api/alvos/{alvo_id}/coletas", json={"coletores": ["buscador"]})
    _rodar(_transporte(bloquear_ddg=True))
    coleta = logado.get(f"/api/alvos/{alvo_id}/coletas").json()[0]
    assert coleta["estado"] == "concluida"
    assert "DuckDuckGo pediu pra parar" in coleta["resumo"]["avisos"]
    assert {a["fonte"] for a in logado.get(f"/api/alvos/{alvo_id}/achados").json()} == {"Bing"}


def test_coleta_recusada_sem_identificador_e_repetida(logado):
    alvo_id = _novo_alvo(logado, identificadores={"dominios": ["exemplo.org"]})
    r = logado.post(f"/api/alvos/{alvo_id}/coletas", json={"coletores": ["apelidos"]})
    assert r.status_code == 422 and "apelidos" in r.text
    assert logado.post(f"/api/alvos/{alvo_id}/coletas", json={"coletores": ["buscador"]}).status_code == 201
    assert logado.post(f"/api/alvos/{alvo_id}/coletas", json={"coletores": ["buscador"]}).status_code == 409
    assert logado.post(f"/api/alvos/{alvo_id}/coletas", json={"coletores": ["inexistente"]}).status_code == 422


def test_apagar_alvo_leva_os_achados(logado, monkeypatch):
    _sem_intervalo(monkeypatch)
    alvo_id = _novo_alvo(logado)
    logado.post(f"/api/alvos/{alvo_id}/coletas", json={"coletores": ["buscador"]})
    _rodar(_transporte())
    with FabricaDeSessao() as s:
        assert s.query(Achado).filter_by(alvo_id=alvo_id).count() > 0
    logado.delete(f"/api/alvos/{alvo_id}")
    with FabricaDeSessao() as s:
        assert s.query(Achado).filter_by(alvo_id=alvo_id).count() == 0


def test_filtro_descarta_o_que_nao_respeita_a_consulta():
    from lynx_api.coleta.buscador import Resultado, condiz

    def r(url, titulo="", trecho=""):
        return Resultado("Bing", "q", url, titulo, trecho)

    q = "site:exemplo.org (filetype:pdf OR filetype:docx)"
    assert condiz(q, r("https://docs.exemplo.org/a.pdf"))
    assert not condiz(q, r("https://web.whatsapp.com/"))
    q = '"@exemplo.org" -site:exemplo.org'
    assert condiz(q, r("https://pastebin.com/x", trecho="contato: ana@exemplo.org"))
    assert not condiz(q, r("https://exemplo.org/contato", trecho="ana@exemplo.org"))
    assert not condiz(q, r("https://outro.com", trecho="nada a ver"))
    q = '"São Paulo" site:linkedin.com/in'
    assert condiz(q, r("https://br.linkedin.com/in/ana", titulo="Ana - Sao Paulo"))
    q = '"fulana" (site:t.me OR site:telegram.me)'
    assert condiz(q, r("https://t.me/fulana"))
    assert not condiz(q, r("https://fulana.com"))
