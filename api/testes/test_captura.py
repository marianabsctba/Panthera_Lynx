import base64
import hashlib
import struct
import zlib
from datetime import datetime, timezone

from lynx_api import arquivos

FINALIDADE = "Avaliar a superfície de exposição pública para o estudo de defesa."


def png_minimo() -> bytes:
    def bloco(tipo, dados):
        return struct.pack(">I", len(dados)) + tipo + dados + struct.pack(">I", zlib.crc32(tipo + dados))

    return b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + bloco(b"IDAT", zlib.compress(b"\x00\xff\x00\xff")) + bloco(b"IEND", b"")


def corpo(alvo_id, **extra):
    img = png_minimo()
    html = "<html><body>perfil público</body></html>"
    c = {
        "alvo_id": alvo_id,
        "url": "https://www.linkedin.com/company/exemplo/",
        "titulo": "Exemplo | LinkedIn",
        "capturada_em": datetime.now(timezone.utc).isoformat(),
        "nota": "Página da empresa",
        "imagem_base64": "data:image/png;base64," + base64.b64encode(img).decode(),
        "html": html,
        "imagem_sha256": hashlib.sha256(img).hexdigest(),
        "html_sha256": hashlib.sha256(html.encode()).hexdigest(),
        "agente": "teste",
    }
    c.update(extra)
    return c


def preparar(logado):
    alvo_id = logado.post("/api/alvos", json={"modo": "organizacao", "nome": "Exemplo", "finalidade": FINALIDADE, "base_legal": "legitimo_interesse"}).json()["id"]
    chave = logado.post("/api/conta/chave-extensao").json()["chave"]
    return alvo_id, {"Authorization": f"Bearer {chave}"}


def test_extensao_sem_chave_ou_com_cookie_nao_entra(logado):
    assert logado.get("/api/extensao/alvos").status_code == 401
    assert logado.get("/api/extensao/alvos", headers={"Authorization": "Bearer lynx_ext_falsa"}).status_code == 401


def test_chave_nao_abre_a_console(cliente, logado):
    _, cab = preparar(logado)
    logado.post("/api/sair")
    assert cliente.get("/api/alvos", headers=cab).status_code == 401


def test_captura_ponta_a_ponta(logado):
    alvo_id, cab = preparar(logado)
    assert [a["nome"] for a in logado.get("/api/extensao/alvos", headers=cab).json()] == ["Exemplo"]
    r = logado.post("/api/extensao/capturas", json=corpo(alvo_id), headers=cab)
    assert r.status_code == 201, r.text
    cid = r.json()["id"]

    lista = logado.get(f"/api/alvos/{alvo_id}/capturas").json()
    assert lista[0]["url"] == "https://www.linkedin.com/company/exemplo/"
    assert logado.get(f"/api/capturas/{cid}/imagem").content.startswith(b"\x89PNG")
    baixado = logado.get(f"/api/capturas/{cid}/html")
    assert "attachment" in baixado.headers["content-disposition"]
    assert baixado.headers["content-security-policy"] == "sandbox"
    assert logado.get(f"/api/capturas/{cid}/conferir").json()["integra"] is True

    acoes = [x["acao"] for x in logado.get(f"/api/auditoria?alvo_id={alvo_id}").json()]
    assert "captura.recebida" in acoes and "captura.baixada" in acoes


def test_hash_que_nao_bate_e_recusado(logado):
    alvo_id, cab = preparar(logado)
    r = logado.post("/api/extensao/capturas", json=corpo(alvo_id, html_sha256="0" * 64), headers=cab)
    assert r.status_code == 422 and "hashes" in r.text


def test_so_png_e_so_web(logado):
    alvo_id, cab = preparar(logado)
    falso = b"GIF89a nada"
    r = logado.post("/api/extensao/capturas", json=corpo(alvo_id, imagem_base64=base64.b64encode(falso).decode(), imagem_sha256=hashlib.sha256(falso).hexdigest()), headers=cab)
    assert r.status_code == 422
    assert logado.post("/api/extensao/capturas", json=corpo(alvo_id, url="file:///etc/passwd"), headers=cab).status_code == 422


def test_arquivo_adulterado_aparece_na_conferencia(logado):
    alvo_id, cab = preparar(logado)
    cid = logado.post("/api/extensao/capturas", json=corpo(alvo_id), headers=cab).json()["id"]
    c = logado.get(f"/api/alvos/{alvo_id}/capturas").json()[0]
    arquivos.caminho(alvo_id, c["html_sha256"], "html").write_text("<html>trocado</html>")
    resultado = logado.get(f"/api/capturas/{cid}/conferir").json()
    assert resultado["html"] is False and resultado["imagem"] is True and resultado["integra"] is False


def test_gerar_outra_chave_revoga_a_anterior(logado):
    _, cab = preparar(logado)
    logado.post("/api/conta/chave-extensao")
    assert logado.get("/api/extensao/alvos", headers=cab).status_code == 401


def test_apagar_alvo_apaga_os_arquivos_e_nao_reusa_numero(logado):
    alvo_id, cab = preparar(logado)
    logado.post("/api/extensao/capturas", json=corpo(alvo_id), headers=cab)
    assert arquivos.pasta_do_alvo(alvo_id).exists()
    logado.delete(f"/api/alvos/{alvo_id}")
    assert not arquivos.pasta_do_alvo(alvo_id).exists()
    novo = logado.post("/api/alvos", json={"modo": "organizacao", "nome": "Outro", "finalidade": FINALIDADE, "base_legal": "legitimo_interesse"}).json()["id"]
    assert novo != alvo_id
