"""Cria um operador pela linha de comando: python -m lynx_api.criar_operador --nome "Ana" --email ana@exemplo.org"""

import argparse
import getpass
import sys

from sqlalchemy import select

from .auditoria import registrar
from .banco import Base, FabricaDeSessao, motor
from .modelos import Operador
from .seguranca import gerar_hash_de_senha


def main() -> int:
    p = argparse.ArgumentParser(description="Cria um operador do Panthera Lynx.")
    p.add_argument("--nome", required=True)
    p.add_argument("--email", required=True)
    a = p.parse_args()

    senha = getpass.getpass("Senha (mínimo 12 caracteres): ")
    if len(senha) < 12:
        print("Senha curta demais.", file=sys.stderr)
        return 1
    if getpass.getpass("Repita a senha: ") != senha:
        print("As senhas não conferem.", file=sys.stderr)
        return 1

    Base.metadata.create_all(motor)
    with FabricaDeSessao() as s:
        email = a.email.strip().lower()
        if s.scalars(select(Operador).where(Operador.email == email)).first():
            print("Já existe operador com esse e-mail.", file=sys.stderr)
            return 1
        op = Operador(nome=a.nome.strip(), email=email, senha_hash=gerar_hash_de_senha(senha))
        s.add(op)
        s.flush()
        registrar(s, "operador.criado", detalhe={"operador_id": op.id, "email": email})
        s.commit()
    print(f"Operador {email} criado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
