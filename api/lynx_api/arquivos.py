"""Arquivos das capturas. O nome é o próprio SHA-256: o mesmo conteúdo nunca vira dois arquivos."""

import hashlib
import shutil
from pathlib import Path

from . import config


def pasta_do_alvo(alvo_id: int) -> Path:
    return config.ARQUIVOS / f"alvo-{int(alvo_id)}"


def guardar(alvo_id: int, conteudo: bytes, extensao: str) -> str:
    sha = hashlib.sha256(conteudo).hexdigest()
    pasta = pasta_do_alvo(alvo_id)
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{sha}.{extensao}"
    if not destino.exists():
        temporario = destino.with_suffix(".parcial")
        temporario.write_bytes(conteudo)
        temporario.replace(destino)
    return sha


def caminho(alvo_id: int, sha: str, extensao: str) -> Path:
    if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
        raise ValueError("hash inválido")
    return pasta_do_alvo(alvo_id) / f"{sha}.{extensao}"


def sha_do_arquivo(p: Path) -> str | None:
    if not p.exists():
        return None
    h = hashlib.sha256()
    with p.open("rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def apagar_do_alvo(alvo_id: int) -> None:
    shutil.rmtree(pasta_do_alvo(alvo_id), ignore_errors=True)
