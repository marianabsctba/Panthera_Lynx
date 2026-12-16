# Panthera Lynx

Plataforma de OSINT para estudo e prática de defesa: levanta o que está exposto em fontes abertas sobre pessoas, organizações e atores de ameaça, sem depender de API de rede social.

Todo alvo nasce com finalidade, base legal e prazo de retenção. Toda ação fica numa auditoria selada, em que cada registro carrega o hash do anterior.

## Três modos

| Modo | Para quê | Regras |
|---|---|---|
| Pessoa | Medir a exposição de alguém | Exige referência ao termo de consentimento, relatório de impacto ou ofício. Monitoramento contínuo só com consentimento. Sem inferência de localização, rotina ou contatos próximos |
| Organização | Superfície de ataque e reputação | Domínios, e-mails expostos, perfis falsos da marca, menções |
| Ator de ameaça | Inteligência de ameaças | Canais e fóruns públicos, apelidos reaproveitados entre plataformas |

## O que a coleta faz e o que não faz

Faz: checagem de apelido em centenas de sites, buscadores, arquivos da web, páginas públicas sem login, Bluesky, Mastodon e canais públicos do Telegram. Para redes que só mostram conteúdo logado (LinkedIn, Instagram, Facebook), a captura é assistida: a pessoa navega com a própria conta e a extensão grava o que aparece na tela, com data e hash.

Não faz: robô logado, conta falsa, quebra de CAPTCHA, rodízio de proxy para fugir de bloqueio, acesso a conteúdo privado.

## Rodar

Com Docker:

```sh
cp .env.exemplo .env   # troque a senha
docker compose up -d --build
docker compose exec api python -m lynx_api.criar_operador --nome "Seu nome" --email voce@exemplo.org
```

A console fica em `http://127.0.0.1:8700`.

Sem Docker (SQLite local), primeiro a console e depois a API:

```sh
cd web && npm install && npm run construir && cd ../api
python -m venv .venv && .venv/bin/pip install -e ".[teste]"
.venv/bin/python -m lynx_api.criar_operador --nome "Seu nome" --email voce@exemplo.org
.venv/bin/uvicorn lynx_api.app:app --port 8700
```

## Testes

```sh
cd api && .venv/bin/python -m pytest
```

## Estado

As sete etapas estão prontas: cadastro de alvo com base legal, sessão de operador, auditoria selada, apagamento por retenção, coletores de apelido (21 sites conferidos), de buscador e de redes abertas (Telegram, Mastodon e Bluesky) com fila e achados na ficha do alvo, coleta automática para monitoramento contínuo, linha do tempo, padrão de horário e grafo de vínculos com provas, alertas por regra, relatórios em PDF, JSON e CSV com conferência pelo hash, e a extensão de captura assistida ([extensao/README.md](extensao/README.md)). Como cada parte funciona está em [docs/arquitetura.md](docs/arquitetura.md).

Para conferir a lista de sites contra os sites reais:

```sh
cd api && .venv/bin/python -m lynx_api.coleta.autoteste
```

## Licença

AGPL-3.0. A fonte da assinatura, Mr De Haviland, é OFL (`api/lynx_api/estatico/fontes`).
