# Arquitetura

## Peças

- **API** (FastAPI, `api/lynx_api`): sessão, alvos, auditoria, retenção. Serve também a console construída.
- **Console** (React com Mantine, `web`): preto com rosa metálico. `npm run construir` gera os arquivos em `api/lynx_api/estatico/console`.
- **Banco**: Postgres no Docker, SQLite quando roda sem Docker.
- **Fila**: a própria tabela `coleta`. O trabalhador roda dentro da API por padrão; com `LYNX_TRABALHADOR_EMBUTIDO=0` roda à parte (`python -m lynx_api.trabalhador`), e no Postgres vários trabalhadores dividem a fila sem pegar a mesma coleta. Sem Redis: uma peça a menos pra subir.
- **Coletores** (`api/lynx_api/coleta`): um módulo por coletor, todos pelo mesmo cliente HTTP, que espera entre pedidos ao mesmo domínio (4 s nos buscadores, 1 s nos demais), limita o tamanho da resposta e para de pedir a quem responde 429.

## Coletores

- **Apelidos**: checa cada apelido em 21 sites com perfil público (`coleta/sites.py`). Cada site tem uma conta de exemplo; `python -m lynx_api.coleta.autoteste` confere a regra de cada um contra o site real, com a conta de exemplo e com um apelido aleatório. Site que não passar sai da lista. Ficaram de fora os que exigem login, os que respondem com desafio anti-robô e os que respondem igual pra qualquer apelido.
- **Buscador**: monta consultas pelo modo do alvo (`coleta/buscador.py`) e lê as páginas de resultado do DuckDuckGo; se ele bloquear, do Bing. Resultado que não respeita a consulta (outro site, sem o termo entre aspas) é descartado, porque buscador às vezes ignora operadores. No modo Pessoa não há consulta por endereço, telefone ou documento.

- **Redes abertas** (`coleta/redes.py`): publicações de canais públicos do Telegram (pela prévia `t.me/s/canal`, até três páginas), do Mastodon e do Bluesky (pelo RSS do perfil). Sem chave, login ou conta. As contas vêm dos endereços do cadastro e, como tentativa, dos apelidos (canal do Telegram, `apelido@mastodon.social`, `apelido.bsky.social`); a tela marca o que veio pelo apelido, porque o mesmo nome pode ser de outra pessoa. O XML dos feeds é lido com `defusedxml`.

Cada achado guarda primeira e última vez em que foi visto e o hash do que foi visto. Coletar de novo não duplica.

## Monitoramento contínuo

Alvo com monitoramento contínuo ganha coletas automáticas quando o intervalo de cada coletor vence: redes abertas a cada 6 horas, buscador todo dia, apelidos toda semana. O trabalhador confere a agenda a cada minuto, não agenda se já houver coleta na fila e registra cada agendamento na auditoria (`coleta.agendada`), sem operador. Pessoa só entra em monitoramento contínuo com consentimento.

## Captura assistida

Para o que só aparece com login, quem navega é o operador, com a própria conta. A extensão (`extensao/`) grava a aba ativa quando ele clica: print da parte visível, HTML, texto selecionado e nota.

- Autenticação por chave própria (`lynx_ext_...`), gerada na console, guardada só como hash, uma ativa por operador. A chave só lista alvos e envia capturas.
- A extensão calcula o SHA-256 do print e do HTML; o servidor recalcula e recusa se não bater. Só PNG, só páginas http ou https.
- Os arquivos ficam em `LYNX_ARQUIVOS/alvo-N/`, com o hash como nome, e são apagados com o alvo (na exclusão e na retenção).
- Cada captura tem um selo: o hash do conjunto (endereço, título, nota, hora do navegador, hora do servidor, hashes dos arquivos). A console confere print, HTML e selo a qualquer momento.
- O HTML capturado só é baixado, com `Content-Security-Policy: sandbox`; a console nunca o abre.
- Recebimento e download de captura entram na auditoria.

## Análise

Calculada na hora a partir do que já foi coletado e capturado (`api/lynx_api/analise/`).

- **Entidades** (`entidades.py`): e-mails, domínios (pelo domínio registrável), contas do Telegram e do fediverso citadas, carteiras de Bitcoin, Ethereum e Monero, e IPs públicos. Carteira de Bitcoin só entra se o dígito verificador bater (base58check ou bech32/bech32m). Telefone e documento não são extraídos. Em publicação, só o conteúdo conta: o título é o nome da própria conta.
- **Linha do tempo** (`linha_do_tempo.py`): publicações, contas, resultados de busca e capturas numa ordem só. Cada evento diz de onde vem a data: publicada (a rede mostra), vista (primeira vez que o Lynx viu) ou capturada (relógio do navegador do operador). Na tela, barras por dia ou por semana e filtros por precisão, fonte e texto.
- **Padrão de horário**: mapa dia da semana × hora, por conta, só com datas de publicação. O fuso é estimado pelo meio das seis horas seguidas com menos publicações, suposto como 4h locais; confiança alta pede pelo menos 200 publicações e quase nada na janela. É hipótese de trabalho. Não é calculado para pessoa.
- **Grafo** (`grafo.py`): alvo, identificadores do cadastro, contas coletadas e entidades citadas. Toda ligação guarda as provas (os endereços onde foi vista). Marca as pontes (entidade citada por duas ou mais contas do alvo) e o que aparece em outros alvos de organização ou ator. Acima de 400 nós, ficam as entidades com mais provas. A tela usa forma para o tipo e cor para a origem (três cores validadas para daltonismo no fundo escuro), e exporta PNG e JSON com as provas; a exportação JSON entra na auditoria.
- **Pessoa**: o grafo só tem o cadastro e as contas da própria pessoa. Nada citado nas publicações entra e não há cruzamento com outros alvos, para não montar rede de contatos.

## Alertas

Regras por alvo, avaliadas ao fim de cada coleta (`api/lynx_api/alertas.py`). Sem IA: cada alerta diz o que disparou e guarda o endereço da prova.

- **Palavra-chave**: publicação ou resultado de busca novo com o termo, palavra inteira, sem diferença de maiúscula ou acento.
- **Entidade nova**: carteira, domínio, e-mail, IP ou conta citada que nunca tinha aparecido no alvo.
- **Conta nova**: conta achada pelo apelido ou conta de rede aberta que ainda não tinha aparecido.
- **Conta sumiu**: conta que existia e agora não existe ou deixou de ser pública. Avisa uma vez; se a conta voltar e sumir de novo, avisa outra vez.
- **Pico de publicações**: uma conta com pelo menos 5 publicações em 24 horas e 3 vezes acima da média diária dos 30 dias anteriores.
- **Em comum com outro alvo**: entidade nova que também aparece em outro alvo de organização ou ator.

Entidade nova, conta nova e pico só disparam a partir da segunda coleta do mesmo coletor: a primeira é a linha de base. Cada regra gera no máximo um alerta por coleta, com até 50 itens. Para pessoa, entidade nova e cruzamento não podem ser criados. Criar e apagar regra, disparo e leitura entram na auditoria. A console mostra o total por ler no menu e no título da aba.

## Relatórios

Gerados na ficha do alvo (`api/lynx_api/relatorio/`), em três formatos a partir dos mesmos dados:

- **PDF**: capa preta com a marca, corpo branco para imprimir. Cadastro e base legal, resumo, linha do tempo com barras por dia ou semana, padrão de horário por conta, vínculos com as provas, alertas, capturas com o print e os hashes conferidos de novo na hora, coletas, histórico do alvo na auditoria e uma página de método e limites. Datas em UTC-3 (`LYNX_FUSO_HORAS`). Fonte DejaVu no Docker, Segoe UI ou Arial no Windows (`LYNX_FONTE_PDF` para trocar).
- **JSON**: tudo, sem corte.
- **CSV**: um ZIP com achados, linha do tempo, ligações, entidades, alertas, capturas e auditoria, em ponto e vírgula e UTF-8 com BOM. Célula que começa com `=`, `+`, `-`, `@`, tabulação ou retorno ganha um apóstrofo na frente, para texto coletado não virar fórmula.

O **hash dos dados** é o SHA-256 do conteúdo em JSON canônico, sem quem gerou e quando: é o mesmo nos três formatos gerados do mesmo estado do alvo, e aparece na capa e no rodapé do PDF. O **hash do arquivo** de cada relatório fica na auditoria (`relatorio.gerado`). Na tela de auditoria, Conferir relatório lê o arquivo no navegador, calcula o hash e só manda o hash ao servidor, que responde se aquele arquivo saiu do Lynx, quando, por quem e de qual alvo. Texto coletado entra escapado no PDF: nada vindo de terceiros é interpretado como marcação. O relatório respeita os limites do modo pessoa.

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
3. Extensão de captura assistida (pronto)
4. Bluesky, Mastodon e Telegram público, e coleta contínua (pronto)
5. Linha do tempo, padrão de horário e grafo (pronto)
6. Alertas por regra, sem IA (pronto)
7. Relatórios em PDF, JSON e CSV, com conferência pelo hash (pronto)

## Fora do escopo, por desenho

Robô logado, conta falsa, quebra de CAPTCHA, rodízio de proxy para fugir de bloqueio, conteúdo privado. No modo Pessoa: localização, rotina e lista de contatos próximos.
