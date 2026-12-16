import csv
import hashlib
import io
import json
import zipfile

from pypdf import PdfReader

from lynx_api.banco import FabricaDeSessao
from lynx_api.modelos import Achado
from lynx_api.relatorio.planilhas import celula

from test_captura import corpo as corpo_da_captura

FINALIDADE = "Documentar a infraestrutura pública do grupo para o estudo de defesa."
BTC = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"
FORMULA = '=HYPERLINK("http://mal.exemplo","clique")'
MARCACAO = '<font size="40">grande</font><script>alert(1)</script> & cia'


def _alvo(logado, modo="ator", nome="Grupo <Teste>"):
    corpo = {"modo": modo, "nome": nome, "finalidade": FINALIDADE, "base_legal": "legitimo_interesse", "identificadores": {"apelidos": ["grupoteste"]}}
    if modo == "pessoa":
        corpo.update(base_legal="consentimento", evidencia_base_legal="Termo assinado em 01/12/2026, pasta 7.")
    alvo_id = logado.post("/api/alvos", json=corpo).json()["id"]
    with FabricaDeSessao() as s:
        for i, texto in enumerate([f"Pague em {BTC}", FORMULA, MARCACAO, "Fale com contato@exemplo.org"]):
            s.add(
                Achado(
                    alvo_id=alvo_id,
                    coletor="redes_abertas",
                    tipo="publicacao",
                    fonte="Telegram",
                    url=f"https://t.me/canalteste/{i + 1}",
                    trecho=texto,
                    dados={"rede": "telegram", "conta": "canalteste", "origem": "endereco", "endereco_da_conta": "https://t.me/canalteste", "publicada_em": f"2026-12-1{i}T12:00:00+00:00"},
                    hash_conteudo="0" * 64,
                )
            )
        s.commit()
    return alvo_id


def _texto_do_pdf(conteudo: bytes) -> str:
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(conteudo)).pages)


def test_tres_formatos_com_o_mesmo_hash_dos_dados(logado):
    alvo_id = _alvo(logado)
    respostas = {f: logado.get(f"/api/alvos/{alvo_id}/relatorio?formato={f}") for f in ("pdf", "json", "csv")}
    for f, r in respostas.items():
        assert r.status_code == 200, (f, r.text[:300])
        assert r.headers["x-lynx-sha256"] == hashlib.sha256(r.content).hexdigest()
        assert "attachment" in r.headers["content-disposition"]
    hashes = {r.headers["x-lynx-hash-dos-dados"] for r in respostas.values()}
    assert len(hashes) == 1
    hash_dos_dados = hashes.pop()
    assert respostas["pdf"].content.startswith(b"%PDF")
    assert json.loads(respostas["json"].content)["relatorio"]["hash_dos_dados"] == hash_dos_dados
    assert hash_dos_dados in _texto_do_pdf(respostas["pdf"].content).replace("\n", "")
    with zipfile.ZipFile(io.BytesIO(respostas["csv"].content)) as z:
        assert hash_dos_dados in z.read("LEIA-ME.txt").decode("utf-8-sig")


def test_gerar_de_novo_sem_mudanca_da_o_mesmo_hash(logado):
    alvo_id = _alvo(logado)
    a = logado.get(f"/api/alvos/{alvo_id}/relatorio?formato=json").headers["x-lynx-hash-dos-dados"]
    b = logado.get(f"/api/alvos/{alvo_id}/relatorio?formato=json").headers["x-lynx-hash-dos-dados"]
    assert a == b


def test_pdf_tem_capa_conteudo_e_nao_interpreta_marcacao(logado):
    alvo_id = _alvo(logado)
    texto = _texto_do_pdf(logado.get(f"/api/alvos/{alvo_id}/relatorio").content)
    assert "RELATÓRIO DO ALVO" in texto and "Grupo <Teste>" in texto
    assert "Legítimo interesse" in texto
    assert "<script>alert(1)</script>" in texto  # aparece como texto, não vira marcação
    assert BTC in texto and "Método e limites" in texto
    assert "Mariana BS" in texto


def test_csv_neutraliza_formula(logado):
    alvo_id = _alvo(logado)
    with zipfile.ZipFile(io.BytesIO(logado.get(f"/api/alvos/{alvo_id}/relatorio?formato=csv").content)) as z:
        nomes = set(z.namelist())
        assert {"achados.csv", "linha_do_tempo.csv", "ligacoes.csv", "entidades.csv", "alertas.csv", "capturas.csv", "auditoria.csv", "LEIA-ME.txt"} <= nomes
        linhas = list(csv.reader(io.StringIO(z.read("achados.csv").decode("utf-8-sig")), delimiter=";"))
    trechos = [linha[6] for linha in linhas[1:]]
    assert "'" + FORMULA in trechos
    assert not any(t.startswith("=") for t in trechos)
    assert celula("-1") == "'-1" and celula("@x") == "'@x" and celula("ok") == "ok"


def test_captura_entra_com_conferencia(logado):
    alvo_id = _alvo(logado, modo="organizacao", nome="Org")
    chave = logado.post("/api/conta/chave-extensao").json()["chave"]
    r = logado.post("/api/extensao/capturas", json=corpo_da_captura(alvo_id), headers={"Authorization": f"Bearer {chave}"})
    assert r.status_code == 201
    dados = json.loads(logado.get(f"/api/alvos/{alvo_id}/relatorio?formato=json").content)
    assert dados["capturas"][0]["conferencia"] == {"imagem": True, "html": True, "manifesto": True}
    texto = _texto_do_pdf(logado.get(f"/api/alvos/{alvo_id}/relatorio").content)
    assert "Capturas assistidas" in texto and "Íntegra" in texto


def test_pessoa_respeita_os_limites(logado):
    alvo_id = _alvo(logado, modo="pessoa", nome="Voluntária")
    dados = json.loads(logado.get(f"/api/alvos/{alvo_id}/relatorio?formato=json").content)
    assert {n["tipo"] for n in dados["grafo"]["nos"]} <= {"alvo", "apelido", "conta"}
    assert dados["padrao_de_horario"]["disponivel"] is False
    texto = _texto_do_pdf(logado.get(f"/api/alvos/{alvo_id}/relatorio").content)
    assert "contato@exemplo.org" not in texto.split("Vínculos")[1].split("Alertas")[0]


def test_conferir_relatorio_pelo_hash(logado):
    alvo_id = _alvo(logado)
    r = logado.get(f"/api/alvos/{alvo_id}/relatorio")
    sha = hashlib.sha256(r.content).hexdigest()
    achado = logado.post("/api/relatorios/conferir", json={"sha256": sha}).json()
    assert achado["encontrado"] and achado["formato"] == "pdf" and achado["alvo_id"] == alvo_id and achado["gerado_por"] == "Analista"
    alterado = hashlib.sha256(r.content + b" ").hexdigest()
    assert logado.post("/api/relatorios/conferir", json={"sha256": alterado}).json() == {"encontrado": False}
    assert logado.post("/api/relatorios/conferir", json={"sha256": "xyz"}).status_code == 422
    acoes = [x["acao"] for x in logado.get(f"/api/auditoria?alvo_id={alvo_id}").json()]
    assert "relatorio.gerado" in acoes


def test_formato_invalido(logado):
    alvo_id = _alvo(logado)
    assert logado.get(f"/api/alvos/{alvo_id}/relatorio?formato=docx").status_code == 422
    assert logado.get("/api/alvos/999/relatorio").status_code == 404
