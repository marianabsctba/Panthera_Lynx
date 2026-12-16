import asyncio
from datetime import timedelta

import httpx

from lynx_api.alertas import casa
from lynx_api.coleta.http import ClienteDeColeta
from lynx_api.modelos import agora
from lynx_api.trabalhador import rodar_uma_vez

FINALIDADE = "Acompanhar o canal público do grupo para o estudo de defesa."
BTC = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"


def _mensagem(n: int, texto: str, quando=None) -> str:
    quando = quando or agora() - timedelta(days=60) + timedelta(minutes=n)
    return f"""<div class="tgme_widget_message" data-post="canalteste/{n}">
      <div class="tgme_widget_message_text">{texto}</div>
      <a class="tgme_widget_message_date"><time datetime="{quando.isoformat()}"></time></a></div>"""


class Rede:
    """Telegram de mentira: o teste troca as mensagens entre uma coleta e outra."""

    def __init__(self) -> None:
        self.mensagens: list[str] = []
        self.canal_existe = True

    def transporte(self) -> httpx.MockTransport:
        def responder(req: httpx.Request) -> httpx.Response:
            u = str(req.url)
            if u.startswith("https://t.me/s/canalteste"):
                if not self.canal_existe:
                    return httpx.Response(302, headers={"Location": "https://t.me/canalteste"})
                if "before=" in u:
                    return httpx.Response(200, text="<div class='tgme_channel_info'></div>")
                return httpx.Response(200, text="<div class='tgme_channel_info'></div>" + "".join(self.mensagens))
            return httpx.Response(200 if u.startswith("https://t.me/") else 404, text="")

        return httpx.MockTransport(responder)

    def coletar(self, logado, alvo_id) -> None:
        assert logado.post(f"/api/alvos/{alvo_id}/coletas", json={"coletores": ["redes_abertas"]}).status_code == 201

        async def tudo():
            async with ClienteDeColeta(transporte=self.transporte(), intervalos={}) as c:
                while await rodar_uma_vez(c):
                    pass

        asyncio.run(tudo())


def _alvo(logado, modo="ator", nome="Grupo Teste"):
    corpo = {"modo": modo, "nome": nome, "finalidade": FINALIDADE, "base_legal": "legitimo_interesse", "identificadores": {"enderecos": ["https://t.me/canalteste"]}}
    if modo == "pessoa":
        corpo.update(base_legal="consentimento", evidencia_base_legal="Termo assinado em 01/12/2026, pasta 7.")
    return logado.post("/api/alvos", json=corpo).json()["id"]


def _regra(logado, alvo_id, tipo, parametro=""):
    return logado.post(f"/api/alvos/{alvo_id}/regras", json={"tipo": tipo, "parametro": parametro})


def _alertas(logado, alvo_id):
    return {a["tipo"]: a for a in logado.get(f"/api/alertas?alvo_id={alvo_id}").json()}


def test_casa_ignora_acento_e_caixa_e_pede_palavra_inteira():
    assert casa("vazamento", "Novo VAZAMENTO publicado")
    assert casa("acao", "Ação coordenada")
    assert not casa("vaza", "vazamento")


def test_palavra_chave_dispara_ja_na_primeira_coleta(logado, monkeypatch):
    monkeypatch.setattr("lynx_api.coleta.http.INTERVALO_PADRAO", 0)
    alvo_id = _alvo(logado)
    assert _regra(logado, alvo_id, "palavra_chave", "Vazamento").status_code == 201
    rede = Rede()
    rede.mensagens = [_mensagem(1, "Novo vazamento de dados"), _mensagem(2, "bom dia")]
    rede.coletar(logado, alvo_id)
    alerta = _alertas(logado, alvo_id)["palavra_chave"]
    assert alerta["total"] == 1 and alerta["itens"][0]["url"] == "https://t.me/canalteste/1"
    assert "Vazamento" in alerta["titulo"]
    # Coletar de novo o mesmo conteúdo não repete o alerta.
    rede.coletar(logado, alvo_id)
    assert len(logado.get(f"/api/alertas?alvo_id={alvo_id}").json()) == 1


def test_entidade_nova_e_conta_nova_so_depois_da_linha_de_base(logado, monkeypatch):
    monkeypatch.setattr("lynx_api.coleta.http.INTERVALO_PADRAO", 0)
    alvo_id = _alvo(logado)
    for tipo in ("entidade_nova", "conta_nova"):
        assert _regra(logado, alvo_id, tipo).status_code == 201
    rede = Rede()
    rede.mensagens = [_mensagem(1, "Site em https://antigo-grupo.net")]
    rede.coletar(logado, alvo_id)
    assert _alertas(logado, alvo_id) == {}  # primeira coleta é a linha de base

    rede.mensagens.append(_mensagem(2, f"Pague em {BTC}, espelho em https://antigo-grupo.net"))
    rede.coletar(logado, alvo_id)
    alerta = _alertas(logado, alvo_id)["entidade_nova"]
    assert alerta["total"] == 1 and alerta["itens"][0]["entidade"] == ["carteira_btc", BTC]
    assert alerta["itens"][0]["url"] == "https://t.me/canalteste/2"
    assert "conta_nova" not in _alertas(logado, alvo_id)


def test_conta_sumiu_avisa_uma_vez(logado, monkeypatch):
    monkeypatch.setattr("lynx_api.coleta.http.INTERVALO_PADRAO", 0)
    alvo_id = _alvo(logado)
    _regra(logado, alvo_id, "conta_sumiu")
    rede = Rede()
    rede.mensagens = [_mensagem(1, "oi")]
    rede.coletar(logado, alvo_id)
    rede.canal_existe = False
    rede.coletar(logado, alvo_id)
    alerta = _alertas(logado, alvo_id)["conta_sumiu"]
    assert alerta["itens"][0]["url"] == "https://t.me/canalteste"
    rede.coletar(logado, alvo_id)
    assert len(logado.get(f"/api/alertas?alvo_id={alvo_id}").json()) == 1


def test_pico_de_publicacoes(logado, monkeypatch):
    monkeypatch.setattr("lynx_api.coleta.http.INTERVALO_PADRAO", 0)
    alvo_id = _alvo(logado)
    _regra(logado, alvo_id, "pico")
    rede = Rede()
    rede.mensagens = [_mensagem(i, f"antiga {i}", agora() - timedelta(days=10 + i)) for i in range(1, 4)]
    rede.coletar(logado, alvo_id)
    rede.mensagens += [_mensagem(10 + i, f"nova {i}", agora() - timedelta(hours=i)) for i in range(6)]
    rede.coletar(logado, alvo_id)
    alerta = _alertas(logado, alvo_id)["pico"]
    assert "6 publicações em 24 horas" in alerta["itens"][0]["texto"]


def test_cruzamento_com_outro_ator(logado, monkeypatch):
    monkeypatch.setattr("lynx_api.coleta.http.INTERVALO_PADRAO", 0)
    from lynx_api.banco import FabricaDeSessao
    from lynx_api.modelos import Achado

    outro = _alvo(logado, nome="Grupo Antigo")
    with FabricaDeSessao() as s:
        s.add(Achado(alvo_id=outro, coletor="redes_abertas", tipo="publicacao", fonte="Telegram", url="https://t.me/x/1", trecho=f"carteira {BTC}", dados={}, hash_conteudo="0" * 64))
        s.commit()
    alvo_id = _alvo(logado)
    _regra(logado, alvo_id, "cruzamento")
    rede = Rede()
    rede.mensagens = [_mensagem(1, f"Pague em {BTC}")]
    rede.coletar(logado, alvo_id)
    alerta = _alertas(logado, alvo_id)["cruzamento"]
    assert alerta["itens"][0]["outros_alvos"] == ["Grupo Antigo"]


def test_regras_de_pessoa_e_validacao(logado):
    pessoa = _alvo(logado, "pessoa", nome="Voluntária")
    r = _regra(logado, pessoa, "entidade_nova")
    assert r.status_code == 422 and "não vale para pessoa" in r.text
    assert _regra(logado, pessoa, "cruzamento").status_code == 422
    assert _regra(logado, pessoa, "conta_sumiu").status_code == 201
    assert _regra(logado, pessoa, "palavra_chave", "x").status_code == 422
    assert _regra(logado, pessoa, "palavra_chave", "golpe").status_code == 201
    assert _regra(logado, pessoa, "palavra_chave", "GOLPE").status_code == 409
    assert _regra(logado, pessoa, "inventado").status_code == 422


def test_lido_e_auditoria(logado, monkeypatch):
    monkeypatch.setattr("lynx_api.coleta.http.INTERVALO_PADRAO", 0)
    alvo_id = _alvo(logado)
    regra = _regra(logado, alvo_id, "palavra_chave", "oi").json()
    rede = Rede()
    rede.mensagens = [_mensagem(1, "oi")]
    rede.coletar(logado, alvo_id)
    assert logado.get("/api/alertas/contagem").json() == {"nao_lidos": 1}
    alerta = logado.get("/api/alertas?nao_lidos=true").json()[0]
    assert alerta["alvo_nome"] == "Grupo Teste"
    lido = logado.post(f"/api/alertas/{alerta['id']}/lido").json()
    assert lido["lido_por"] == "Analista"
    assert logado.get("/api/alertas/contagem").json() == {"nao_lidos": 0}
    assert logado.delete(f"/api/regras/{regra['id']}").status_code == 204
    acoes = [r["acao"] for r in logado.get(f"/api/auditoria?alvo_id={alvo_id}").json()]
    for acao in ("regra.criada", "alerta.disparado", "alerta.lido", "regra.apagada"):
        assert acao in acoes, acao
