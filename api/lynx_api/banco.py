from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from . import config


class Base(DeclarativeBase):
    pass


def criar_motor(url: str):
    if url.startswith("sqlite:///"):
        caminho = url.removeprefix("sqlite:///")
        if caminho != ":memory:":
            Path(caminho).parent.mkdir(parents=True, exist_ok=True)
        motor = create_engine(url, connect_args={"check_same_thread": False})

        @event.listens_for(motor, "connect")
        def _chaves_estrangeiras(conexao, _):
            conexao.execute("PRAGMA foreign_keys=ON")

        return motor
    return create_engine(url, pool_pre_ping=True)


motor = criar_motor(config.BANCO)
FabricaDeSessao = sessionmaker(bind=motor, expire_on_commit=False)


def sessao_do_banco() -> Iterator[Session]:
    with FabricaDeSessao() as s:
        yield s
