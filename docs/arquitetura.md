# Arquitetura

## Peças

- **API** (FastAPI, `api/lynx_api`): sessão, alvos, auditoria, retenção. Serve também a console construída.
- **Console** (React com Mantine, `web`): preto com rosa metálico. `npm run construir` gera os arquivos em `api/lynx_api/estatico/console`.
- **Banco**: Postgres no Docker, SQLite quando roda sem Docker.
- **Fila e coletores** (etapa 2): Redis com worker, um módulo por coletor, ritmo limitado por domínio.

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
2. Coletores de apelido e de buscador
3. Extensão de captura assistida
4. Bluesky, Mastodon e Telegram público
5. Linha do tempo e grafo
6. IA local e alertas
7. Relatórios em JSON, CSV e PDF

## Fora do escopo, por desenho

Robô logado, conta falsa, quebra de CAPTCHA, rodízio de proxy para fugir de bloqueio, conteúdo privado. No modo Pessoa: localização, rotina e lista de contatos próximos.
