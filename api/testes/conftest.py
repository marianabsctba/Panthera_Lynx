import os
import tempfile
from pathlib import Path

import pytest

_pasta = tempfile.mkdtemp(prefix="lynx-teste-")
os.environ["LYNX_TRABALHADOR_EMBUTIDO"] = "0"
os.environ["LYNX_ARQUIVOS"] = str(Path(_pasta) / "arquivos")
os.environ["LYNX_BANCO"] = f"sqlite:///{Path(_pasta) / 'teste.db'}"

from fastapi.testclient import TestClient  # noqa: E402

from lynx_api.app import app  # noqa: E402
from lynx_api.banco import Base, FabricaDeSessao, motor  # noqa: E402
from lynx_api.modelos import Operador  # noqa: E402
from lynx_api.seguranca import gerar_hash_de_senha  # noqa: E402

SENHA = "senha-de-teste-longa"


@pytest.fixture()
def cliente():
    Base.metadata.drop_all(motor)
    Base.metadata.create_all(motor)
    with FabricaDeSessao() as s:
        s.add(Operador(nome="Analista", email="analista@exemplo.org", senha_hash=gerar_hash_de_senha(SENHA)))
        s.commit()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def logado(cliente):
    r = cliente.post("/api/entrar", json={"email": "analista@exemplo.org", "senha": SENHA})
    assert r.status_code == 200
    return cliente
