# Arquitetura

## Peças

- **API** (FastAPI, `api/lynx_api`): sessão, alvos, auditoria, retenção. Serve também a console construída.
- **Console** (React com Mantine, `web`): preto com rosa metálico. `npm run construir` gera os arquivos em `api/lynx_api/estatico/console`.
- **Banco**: Postgres no Docker, SQLite quando roda sem Docker.
- **Fila**: a própria tabela `coleta`. O trabalhador roda dentro da API por padrão; com `LYNX_TRABALHADOR_EMBUTIDO=0` roda à parte (`python -m lynx_api.trabalhador`), e no Postgres vários trabalhadores dividem a fila sem pegar a mesma coleta. Sem Redis: uma peça a menos pra subir.
- **Coletores** (`api/lynx_api/coleta`): um módulo por coletor, todos pelo mesmo cliente HTTP, que espera entre pedidos ao mesmo domínio (4 s nos buscadores, 1 s nos demais), limita o tamanho da resposta e para de pedir a quem responde 429.

## Coletores

- **Apelidos**: checa cada apelido em sites com perfil público (`coleta/sites.py`). Cada site tem uma conta de exemplo; `python -m lynx_api.coleta.autoteste` confere a regra de cada um contra o site real, com a conta de exemplo e com um apelido aleatório. Site que não passar sai da lista. Ficaram de fora os que exigem login, os que respondem com desafio anti-robô e os que respondem igual pra qualquer apelido.
- **Buscador**: monta consultas pelo modo do alvo (`coleta/buscador.py`) e lê as páginas de resultado do DuckDuckGo; se ele bloquear, do Bing. Resultado que não respeita a consulta (outro site, sem o termo entre aspas) é descartado, porque buscador às vezes ignora operadores. No modo Pessoa não há consulta por endereço, telefone ou documento.

Cada achado guarda primeira e última vez em que foi visto e o hash do que foi visto. Coletar de novo não duplica.

## Regras que o código garante

- Alvo sem finalidade de pelo menos 20 caracteres não entra.
- Pessoa sem referência à evidência da base legal não entra.
- Consentimento sem referência ao termo não entra.
- Pessoa com monitoramento contínuo só com consentimento.
- Retenção de 1 a 365 dias. Vencido o prazo, o alvo é apagado na subida da API, e a auditoria guarda só o fato.
- Abrir a ficha de um alvo gera registro de consulta.
- Cada registro de auditoria guarda o hash do anterior. `GET /api/auditoria/conferir` refaz a corrente e aponta onde quebrou.
- Senha com scrypt, sessão em cookie HttpOnly e SameSite Strict, token guardado só como hash.

## Etapas

1. Esqueleto, cadastro de alvo e auditoria (pronto)
2. Coletores de apelido e de buscador (pronto)
3. Extensão de captura assistida
4. Bluesky, Mastodon e Telegram público
5. Linha do tempo e grafo
6. IA local e alertas
7. Relatórios em JSON, CSV e PDF

## Fora do escopo, por desenho

Robô logado, conta falsa, quebra de CAPTCHA, rodízio de proxy para fugir de bloqueio, conteúdo privado. No modo Pessoa: localização, rotina e lista de contatos próximos.
