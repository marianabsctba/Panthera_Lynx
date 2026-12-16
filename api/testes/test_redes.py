import asyncio
from datetime import timedelta

import httpx
from sqlalchemy import update

from lynx_api.banco import FabricaDeSessao
from lynx_api.coleta.http import ClienteDeColeta
from lynx_api.coleta.redes import Conta, contas_do_alvo, ler_pagina_do_telegram, ler_rss
from lynx_api.modelos import Coleta, agora
from lynx_api.trabalhador import agendar_continuas, rodar_uma_vez

FINALIDADE = "Acompanhar canais públicos do ator para o estudo de defesa."

TELEGRAM = """
<div class="tgme_channel_info"></div>
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="canalteste/41">
  <div class="tgme_widget_message_owner_name">Canal Teste</div>
  <div class="tgme_widget_message_text">Novo <b>vazamento</b> publicado<br>amanhã</div>
  <a class="tgme_widget_message_photo_wrap" style="width:10px;background-image:url('https://cdn.exemplo/foto.jpg')"></a>
  <span class="tgme_widget_message_views">1.2K</span>
  <a class="tgme_widget_message_date"><time datetime="2026-12-10T12:00:00+00:00"></time></a>
</div></div>
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="canalteste/42">
  <div class="tgme_widget_message_text">Segunda mensagem</div>
  <a class="tgme_widget_message_date"><time datetime="2026-12-11T08:30:00+00:00"></time></a>
</div></div>
"""

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel><title>teste</title>
<item><guid>https://mastodon.social/@teste/1</guid><link>https://mastodon.social/@teste/1</link>
<pubDate>Thu, 10 Dec 2026 13:56:30 +0000</pubDate><description>&lt;p&gt;Olá &lt;a href="x"&gt;mundo&lt;/a&gt;&lt;/p&gt;</description>
<media:content url="https://files.exemplo/img.png" type="image/png"/></item>
<item><link>https://bsky.app/profile/teste.bsky.social/post/abc</link><pubDate>16 Dec 2026 18:24 +0000</pubDate><description>Texto puro</description></item>
</channel></rss>"""

BOMBA = """<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]><rss><channel><item><description>&b;</description></item></channel></rss>"""


def test_contas_do_alvo():
    contas = contas_do_alvo(
        {
            "enderecos": ["https://t.me/s/canalteste", "https://infosec.exchange/@fulana", "https://bsky.app/profile/Fulana.com", "https://exemplo.org/qualquer"],
            "apelidos": ["fulana"],
        }
    )
    nomes = {(c.rede, c.nome, c.origem) for c in contas}
    assert ("telegram", "canalteste", "endereco") in nomes
    assert ("mastodon", "fulana@infosec.exchange", "endereco") in nomes
    assert ("bluesky", "fulana.com", "endereco") in nomes
    assert ("mastodon", "fulana@mastodon.social", "apelido") in nomes
    assert ("bluesky", "fulana.bsky.social", "apelido") in nomes
    # "fulana" tem 6 letras: vale como canal do Telegram.
    assert ("telegram", "fulana", "apelido") in nomes
    assert not any("exemplo.org" in c.nome for c in contas)


def test_endereco_do_cadastro_ganha_do_apelido():
    contas = contas_do_alvo({"enderecos": ["https://t.me/canalteste"], "apelidos": ["canalteste"]})
    assert [c.origem for c in contas if c.rede == "telegram"] == ["endereco"]


def test_leitura_do_telegram():
    pubs, anterior, existe = ler_pagina_do_telegram(TELEGRAM, Conta("telegram", "canalteste", "endereco"))
    assert existe and anterior == 41
    assert pubs[0].url == "https://t.me/canalteste/41"
    assert pubs[0].texto == "Novo vazamento publicado\namanhã"
    assert pubs[0].midias == ["https://cdn.exemplo/foto.jpg"]
    assert pubs[0].extra == {"visualizacoes": "1.2K"}
    assert pubs[1].publicada_em == "2026-12-11T08:30:00+00:00"


def test_leitura_de_rss():
    pubs = ler_rss(RSS, Conta("mastodon", "teste@mastodon.social", "endereco"))
    assert pubs[0].texto == "Olá mundo"
    assert pubs[0].publicada_em == "2026-12-10T13:56:30+00:00"
    assert pubs[0].midias == ["https://files.exemplo/img.png"]
    assert pubs[1].publicada_em == "2026-12-16T18:24:00+00:00"


def test_rss_com_entidade_maliciosa_e_recusado():
    import pytest
    from defusedxml import DTDForbidden, EntitiesForbidden

    with pytest.raises((EntitiesForbidden, DTDForbidden)):
        ler_rss(BOMBA, Conta("mastodon", "x@y.org", "endereco"))


def _transporte():
    def responder(req: httpx.Request) -> httpx.Response:
        u = str(req.url)
        if u.startswith("https://t.me/s/canalteste"):
            if "before=" in u:
                return httpx.Response(200, text="<div class='tgme_channel_info'></div>")
            return httpx.Response(200, text=TELEGRAM)
        if u.startswith("https://t.me/s/"):
            # Canal inexistente: o Telegram manda para a página comum.
            return httpx.Response(302, headers={"Location": u.replace("/s/", "/")})
        if u.startswith("https://t.me/"):
            return httpx.Response(200, text="<html></html>")
        if u == "https://mastodon.social/@canalteste.rss":
            return httpx.Response(200, text=RSS)
        return httpx.Response(404)

    return httpx.MockTransport(responder)


def _rodar():
    async def tudo():
        async with ClienteDeColeta(transporte=_transporte(), intervalos={}) as c:
            while await rodar_uma_vez(c):
                pass

    asyncio.run(tudo())


def _alvo(logado, **extra):
    corpo = {"modo": "ator", "nome": "Grupo Teste", "finalidade": FINALIDADE, "base_legal": "legitimo_interesse", "identificadores": {"enderecos": ["https://t.me/canalteste"], "apelidos": ["canalteste"]}}
    corpo.update(extra)
    return logado.post("/api/alvos", json=corpo).json()["id"]


def test_coleta_de_redes_abertas(logado, monkeypatch):
    monkeypatch.setattr("lynx_api.coleta.http.INTERVALO_PADRAO", 0)
    alvo_id = _alvo(logado)
    assert logado.post(f"/api/alvos/{alvo_id}/coletas", json={"coletores": ["redes_abertas"]}).status_code == 201
    _rodar()
    coleta = logado.get(f"/api/alvos/{alvo_id}/coletas").json()[0]
    assert coleta["estado"] == "concluida", coleta
    contas = {(c["rede"], c["conta"]): c for c in coleta["resumo"]["contas"]}
    assert contas[("telegram", "canalteste")]["publicacoes"] == 2
    assert contas[("mastodon", "canalteste@mastodon.social")]["publicacoes"] == 2
    assert contas[("bluesky", "canalteste.bsky.social")]["existe"] is False
    achados = [a for a in logado.get(f"/api/alvos/{alvo_id}/achados").json() if a["tipo"] == "publicacao"]
    assert {a["fonte"] for a in achados} == {"Telegram", "Mastodon"}
    tg = next(a for a in achados if a["url"] == "https://t.me/canalteste/41")
    assert tg["dados"]["origem"] == "endereco" and tg["dados"]["publicada_em"] == "2026-12-10T12:00:00+00:00"


def test_canal_inexistente_nao_gera_publicacao(logado, monkeypatch):
    monkeypatch.setattr("lynx_api.coleta.http.INTERVALO_PADRAO", 0)
    alvo_id = _alvo(logado, identificadores={"enderecos": ["https://t.me/naoexiste"]})
    logado.post(f"/api/alvos/{alvo_id}/coletas", json={"coletores": ["redes_abertas"]})
    _rodar()
    coleta = logado.get(f"/api/alvos/{alvo_id}/coletas").json()[0]
    assert coleta["resumo"]["contas"][0]["existe"] is False
    assert logado.get(f"/api/alvos/{alvo_id}/achados").json() == []


def test_redes_abertas_precisa_de_endereco_ou_apelido(logado):
    alvo_id = _alvo(logado, identificadores={"dominios": ["exemplo.org"]})
    r = logado.post(f"/api/alvos/{alvo_id}/coletas", json={"coletores": ["redes_abertas"]})
    assert r.status_code == 422 and "enderecos ou apelidos" in r.text


def test_agendamento_so_para_monitoramento_continuo(logado):
    continuo = _alvo(logado, monitoramento_continuo=True)
    pontual = _alvo(logado, nome="Outro")
    assert agendar_continuas() == 3  # apelidos, buscador e redes abertas
    coletores = {c["coletor"] for c in logado.get(f"/api/alvos/{continuo}/coletas").json()}
    assert coletores == {"apelidos", "buscador", "redes_abertas"}
    assert logado.get(f"/api/alvos/{pontual}/coletas").json() == []
    # Com coleta na fila, não agenda de novo.
    assert agendar_continuas() == 0
    # Coleta antiga e terminada: agenda de novo só o que venceu.
    with FabricaDeSessao() as s:
        s.execute(update(Coleta).values(estado="concluida"))
        s.execute(update(Coleta).where(Coleta.coletor == "redes_abertas").values(pedida_em=agora() - timedelta(hours=7)))
        s.commit()
    assert agendar_continuas() == 1
    acoes = [r["acao"] for r in logado.get(f"/api/auditoria?alvo_id={continuo}").json()]
    assert acoes.count("coleta.agendada") == 4
