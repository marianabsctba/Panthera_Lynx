from datetime import timedelta

from sqlalchemy import update

from lynx_api.banco import FabricaDeSessao
from lynx_api.modelos import Alvo, RegistroDeAuditoria, agora
from lynx_api.retencao import apagar_vencidos

FINALIDADE = "Avaliar a superfície de exposição pública para o estudo de defesa."


def alvo(**extra):
    base = {
        "modo": "organizacao",
        "nome": "Empresa Exemplo",
        "identificadores": {"dominios": ["exemplo.org", " exemplo.org "], "apelidos": []},
        "finalidade": FINALIDADE,
        "base_legal": "legitimo_interesse",
    }
    base.update(extra)
    return base


def test_sem_sessao_nao_entra(cliente):
    assert cliente.get("/api/alvos").status_code == 401


def test_senha_errada_fica_na_auditoria(cliente, logado):
    logado.post("/api/sair")
    r = cliente.post("/api/entrar", json={"email": "analista@exemplo.org", "senha": "errada"})
    assert r.status_code == 401
    cliente.post("/api/entrar", json={"email": "analista@exemplo.org", "senha": "senha-de-teste-longa"})
    acoes = [x["acao"] for x in cliente.get("/api/auditoria").json()]
    assert "sessao.falha" in acoes


def test_cria_organizacao_e_limpa_identificadores(logado):
    r = logado.post("/api/alvos", json=alvo())
    assert r.status_code == 201, r.text
    assert r.json()["identificadores"]["dominios"] == ["exemplo.org"]


def test_finalidade_curta_recusada(logado):
    assert logado.post("/api/alvos", json=alvo(finalidade="curta")).status_code == 422


def test_pessoa_exige_evidencia(logado):
    r = logado.post("/api/alvos", json=alvo(modo="pessoa", nome="Fulana"))
    assert r.status_code == 422
    assert "evidência" in r.text


def test_pessoa_monitoramento_continuo_so_com_consentimento(logado):
    r = logado.post("/api/alvos", json=alvo(modo="pessoa", nome="Fulana", evidencia_base_legal="Relatório de impacto RIPD-2026-07", monitoramento_continuo=True))
    assert r.status_code == 422
    r = logado.post(
        "/api/alvos",
        json=alvo(modo="pessoa", nome="Fulana", base_legal="consentimento", evidencia_base_legal="Termo assinado em 10/12/2026, pasta TC-014", monitoramento_continuo=True),
    )
    assert r.status_code == 201, r.text


def test_consultar_alvo_gera_registro(logado):
    alvo_id = logado.post("/api/alvos", json=alvo()).json()["id"]
    logado.get(f"/api/alvos/{alvo_id}")
    acoes = [x["acao"] for x in logado.get(f"/api/auditoria?alvo_id={alvo_id}").json()]
    assert acoes == ["alvo.consultado", "alvo.criado"]


def test_corrente_integra_e_detecta_adulteracao(logado):
    logado.post("/api/alvos", json=alvo())
    logado.post("/api/alvos", json=alvo(nome="Outra"))
    assert logado.get("/api/auditoria/conferir").json()["integra"] is True
    with FabricaDeSessao() as s:
        s.execute(update(RegistroDeAuditoria).where(RegistroDeAuditoria.acao == "alvo.criado").values(operador_nome="outra pessoa"))
        s.commit()
    resultado = logado.get("/api/auditoria/conferir").json()
    assert resultado["integra"] is False
    assert resultado["quebra_em"] is not None


def test_retencao_apaga_vencido(logado):
    alvo_id = logado.post("/api/alvos", json=alvo()).json()["id"]
    with FabricaDeSessao() as s:
        s.execute(update(Alvo).where(Alvo.id == alvo_id).values(expira_em=agora() - timedelta(days=1)))
        s.commit()
        assert apagar_vencidos(s) == 1
    assert logado.get(f"/api/alvos/{alvo_id}").status_code == 404
    acoes = [x["acao"] for x in logado.get(f"/api/auditoria?alvo_id={alvo_id}").json()]
    assert "alvo.apagado_por_retencao" in acoes
    assert logado.get("/api/auditoria/conferir").json()["integra"] is True
