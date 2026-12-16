import os
from pathlib import Path

# Sem variável, o banco é um SQLite local: dá pra rodar tudo sem Docker.
BANCO = os.environ.get("LYNX_BANCO", f"sqlite:///{Path.cwd() / 'dados' / 'lynx.db'}")

# Em produção, atrás de HTTPS, o cookie de sessão precisa ser Secure.
COOKIE_SEGURO = os.environ.get("LYNX_COOKIE_SEGURO", "0") == "1"

SESSAO_HORAS = int(os.environ.get("LYNX_SESSAO_HORAS", "8"))

# Retenção padrão de um alvo quando o cadastro não informa outra.
RETENCAO_PADRAO_DIAS = int(os.environ.get("LYNX_RETENCAO_PADRAO_DIAS", "90"))
RETENCAO_MAXIMA_DIAS = int(os.environ.get("LYNX_RETENCAO_MAXIMA_DIAS", "365"))

# A API roda o trabalhador da fila no mesmo processo. Com 0, ele roda à parte: python -m lynx_api.trabalhador
TRABALHADOR_EMBUTIDO = os.environ.get("LYNX_TRABALHADOR_EMBUTIDO", "1") == "1"

# Onde ficam os arquivos das capturas (print e HTML). Um diretório por alvo, apagado junto com ele.
ARQUIVOS = Path(os.environ.get("LYNX_ARQUIVOS", str(Path.cwd() / "dados" / "arquivos")))
CAPTURA_IMAGEM_MAXIMA = 12 * 1024 * 1024
CAPTURA_HTML_MAXIMO = 8 * 1024 * 1024
