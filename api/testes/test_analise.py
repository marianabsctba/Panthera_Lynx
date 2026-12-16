from datetime import datetime, timedelta, timezone

from lynx_api.analise.entidades import dominio_registravel, extrair
from lynx_api.analise.linha_do_tempo import estimar_fuso
from lynx_api.banco import FabricaDeSessao
from lynx_api.modelos import Achado

FINALIDADE = "Mapear a infraestrutura citada pelo grupo para o estudo de defesa."
BTC = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"
BECH32 = "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"


def test_extracao_de_entidades():
    texto = (
        f"Contato: Vendas@Grupo-Teste.com.br, painel em https://painel.grupo-teste.com.br/login e http://8.8.8.8/x. "
        f"Pagamento {BTC} ou {BECH32}. Falso: {BTC[:-1]}X e {BECH32[:-1]}p. "
        "Canal t.me/s/canalreserva, siga @fulano@infosec.exchange. IP interno 10.0.0.1. "
        "ETH 0x52908400098527886E0F7030069857D2E4169EE7"
    )
    achadas = {(e.tipo, e.valor) for e in extrair(texto)}
    assert ("email", "vendas@grupo-teste.com.br") in achadas
    assert ("dominio", "grupo-teste.com.br") in achadas
    assert ("carteira_btc", BTC) in achadas and ("carteira_btc", BECH32) in achadas
    assert not any(t == "carteira_btc" and v not in (BTC, BECH32) for t, v in achadas)
    assert ("telegram", "canalreserva") in achadas
    assert ("fediverso", "fulano@infosec.exchange") in achadas
    assert ("email", "fulano@infosec.exchange") not in achadas
    assert ("ip", "8.8.8.8") in achadas and ("ip", "10.0.0.1") not in achadas
    assert ("carteira_eth", "0x52908400098527886e0f7030069857d2e4169ee7") in achadas
    # Telefone e documento não são extraídos.
    assert not any(t in ("telefone", "cpf") for t, _ in achadas)


def test_dominio_registravel():
    assert dominio_registravel("www.a.b.exemplo.com.br") == "exemplo.com.br"
    assert dominio_registravel("sub.exemplo.org") == "exemplo.org"


def test_estimativa_de_fuso():
    # Grupo que publica das 9h às 23h no horário de Moscou (UTC+3): silêncio local de 1h às 7h.
    horas = [(h - 3) % 24 for h in range(9, 24) for _ in range(14)]
    r = estimar_fuso(horas)
    assert r["fuso"] == 3 and r["confianca"] == "alta"
    # O mesmo padrão com pouca amostra não passa de confiança baixa.
    assert estimar_fuso(horas[::7])["confianca"] == "baixa"
    assert estimar_fuso([1, 2, 3])["confianca"] == "insuficiente"


def _alvo(logado, modo, nome="Grupo Teste", **extra):
    corpo = {"modo": modo, "nome": nome, "finalidade": FINALIDADE, "base_legal": "legitimo_interesse", "identificadores": {"apelidos": ["grupoteste"]}}
    if modo == "pessoa":
        corpo.update(base_legal="consentimento", evidencia_base_legal="Termo assinado em 01/12/2026, pasta 7.")
    corpo.update(extra)
    return logado.post("/api/alvos", json=corpo).json()["id"]


def _publicacoes(alvo_id, conta, textos, inicio=datetime(2026, 12, 1, 9, tzinfo=timezone.utc), passo=timedelta(hours=1)):
    with FabricaDeSessao() as s:
        for i, t in enumerate(textos):
            s.add(
                Achado(
                    alvo_id=alvo_id,
                    coletor="redes_abertas",
                    tipo="publicacao",
                    fonte="Telegram",
                    url=f"https://t.me/{conta}/{i + 1}",
                    titulo=f"{conta}@exemplo.social",
                    trecho=t,
                    dados={"rede": "telegram", "conta": conta, "origem": "endereco", "endereco_da_conta": f"https://t.me/{conta}", "publicada_em": (inicio + passo * i).isoformat()},
                    hash_conteudo="0" * 64,
                )
            )
        s.add(Achado(alvo_id=alvo_id, coletor="apelidos", tipo="conta", fonte="GitHub", url="https://github.com/grupoteste", dados={"apelido": "grupoteste"}, hash_conteudo="0" * 64))
        s.commit()


TEXTOS = [f"Novo lote, pague em {BTC}", "Espelho em https://espelho-grupo.net/x", f"Reserva t.me/canalreserva e {BTC}"]


def test_grafo_de_ator_tem_entidades_com_provas(logado):
    alvo_id = _alvo(logado, "ator")
    _publicacoes(alvo_id, "canalteste", TEXTOS)
    g = logado.get(f"/api/alvos/{alvo_id}/grafo").json()
    nos = {n["id"]: n for n in g["nos"]}
    assert f"carteira_btc:{BTC}" in nos and "dominio:espelho-grupo.net" in nos
    assert "conta:https://t.me/canalreserva" in nos
    assert "conta:https://github.com/grupoteste" in nos
    aresta = next(a for a in g["arestas"] if a["para"] == f"carteira_btc:{BTC}")
    assert aresta["de"] == "conta:https://t.me/canalteste"
    assert aresta["provas"] == ["https://t.me/canalteste/1", "https://t.me/canalteste/3"]
    assert all(a["provas"] or a["relacao"] == "cadastro" for a in g["arestas"])
    # O título da publicação (nome da conta) não vira e-mail citado.
    assert not any(n["tipo"] == "email" for n in g["nos"])


def test_endereco_do_cadastro_e_a_mesma_conta_coletada(logado):
    alvo_id = _alvo(logado, "ator", identificadores={"enderecos": ["https://t.me/s/canalteste"]})
    _publicacoes(alvo_id, "canalteste", TEXTOS[:1])
    nos = logado.get(f"/api/alvos/{alvo_id}/grafo").json()["nos"]
    telegram = [n for n in nos if "t.me" in n["id"]]
    assert len(telegram) == 1 and set(telegram[0]["origem"]) == {"cadastro", "coleta"}
    arestas = logado.get(f"/api/alvos/{alvo_id}/grafo").json()["arestas"]
    ate_o_canal = [a for a in arestas if a["para"] == telegram[0]["id"]]
    assert len(ate_o_canal) == 1 and ate_o_canal[0]["provas"] == ["https://t.me/canalteste"]


def test_grafo_de_pessoa_nao_traz_nada_citado(logado):
    alvo_id = _alvo(logado, "pessoa", nome="Voluntária")
    _publicacoes(alvo_id, "voluntaria", TEXTOS + ["Falei com amiga@exemplo.org e @amigo@mastodon.social"])
    g = logado.get(f"/api/alvos/{alvo_id}/grafo").json()
    tipos = {n["tipo"] for n in g["nos"]}
    assert tipos <= {"alvo", "apelido", "conta"}
    assert {n["id"] for n in g["nos"] if n["tipo"] == "conta"} == {"conta:https://t.me/voluntaria", "conta:https://github.com/grupoteste"}
    assert g["citacoes"] == 0 and g["cruzamentos"] == [] and g["regra"]


def test_cruzamento_entre_atores_mas_nunca_com_pessoa(logado):
    a1 = _alvo(logado, "ator", nome="Grupo A")
    a2 = _alvo(logado, "ator", nome="Grupo B", identificadores={"apelidos": ["grupob"]})
    p = _alvo(logado, "pessoa", nome="Pessoa", identificadores={"apelidos": ["pessoa1"]})
    _publicacoes(a1, "canala", TEXTOS[:1])
    _publicacoes(a2, "canalb", [f"Mesma carteira {BTC}"])
    _publicacoes(p, "pessoa1", [f"Doação para {BTC}"])
    g = logado.get(f"/api/alvos/{a1}/grafo").json()
    assert [(c["nome"], c["total"]) for c in g["cruzamentos"] if c["nome"] != "Grupo B"] == []
    cruz = next(c for c in g["cruzamentos"] if c["nome"] == "Grupo B")
    assert f"carteira_btc:{BTC}" in cruz["em_comum"]
    no = next(n for n in g["nos"] if n["id"] == f"carteira_btc:{BTC}")
    assert [o["nome"] for o in no["outros_alvos"]] == ["Grupo B"]


def test_linha_do_tempo_e_padrao(logado):
    ator = _alvo(logado, "ator")
    _publicacoes(ator, "canalteste", TEXTOS)
    r = logado.get(f"/api/alvos/{ator}/linha-do-tempo").json()
    precisoes = [e["precisao"] for e in r["eventos"]]
    assert precisoes.count("publicada") == 3 and precisoes.count("vista") == 1
    assert r["eventos"][0]["quando"] >= r["eventos"][-1]["quando"]
    padrao = r["padrao"]
    assert padrao["disponivel"] and len(padrao["horarios"]) == 3
    assert padrao["contas"] == ["Telegram canalteste"]
    assert padrao["estimativas"]["Telegram canalteste"]["confianca"] == "insuficiente"

    pessoa = _alvo(logado, "pessoa", nome="Voluntária")
    _publicacoes(pessoa, "voluntaria", TEXTOS)
    r = logado.get(f"/api/alvos/{pessoa}/linha-do-tempo").json()
    assert len(r["eventos"]) == 4
    assert r["padrao"]["disponivel"] is False and "horarios" not in r["padrao"]


def test_exportar_grafo_fica_na_auditoria(logado):
    alvo_id = _alvo(logado, "organizacao", nome="Org")
    r = logado.get(f"/api/alvos/{alvo_id}/grafo/exportar")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert r.json()["exportado_por"] == "Analista"
    acoes = [x["acao"] for x in logado.get(f"/api/auditoria?alvo_id={alvo_id}").json()]
    assert "grafo.exportado" in acoes
