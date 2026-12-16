# Extensão de captura assistida

Grava a página que você está vendo, navegando com a sua própria conta, na ficha de um alvo do Panthera Lynx: print da parte visível, HTML da página, texto selecionado e uma nota sua. Os hashes SHA-256 são calculados no navegador e conferidos no servidor; se não baterem, a captura é recusada.

Serve para as redes que só mostram conteúdo a quem está logado (LinkedIn, Instagram, Facebook, X), sem robô e sem conta falsa: quem navega é você.

## O que ela faz e o que não faz

- Age só na aba ativa e só quando você clica em Capturar. A permissão sobre a aba vem do próprio clique no ícone.
- Não navega, não clica, não rola a página e não lê nada em segundo plano.
- Fala só com o servidor do Lynx que você configurar. Fora do computador local, só por HTTPS.
- A chave fica guardada neste navegador e só lista alvos e envia capturas: não abre a console.

## Instalar (Chrome, Edge, Brave)

1. Abra `chrome://extensions` (no Edge, `edge://extensions`).
2. Ligue o Modo do desenvolvedor.
3. Clique em Carregar sem compactação e escolha esta pasta `extensao`.
4. Na console do Lynx, no menu da sua conta, abra Chave da extensão e gere uma chave.
5. Clique no ícone da pantera, informe o servidor (`http://127.0.0.1:8700` por padrão) e cole a chave.

## Limites

- O print é da parte visível da tela. Para registrar uma página longa, role e capture de novo: cada captura fica com o próprio selo.
- O HTML é o da página no momento da captura, com o que o site já tinha carregado. Imagens e scripts externos não vão junto.
- O HTML capturado nunca é aberto pela console: ele só é baixado, porque é conteúdo de terceiros e pode conter script.
