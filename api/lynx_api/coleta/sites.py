"""Sites em que um apelido é checado só por página pública.

Cada site diz como reconhecer a conta:
- "status": 200 é conta, 404 ou 410 é ausência;
- "texto_ausente": 200 com esse texto é ausência, 200 sem ele é conta;
- "texto_presente": 200 com esse texto é conta, sem ele é ausência.

`exemplo` é uma conta pública conhecida (em geral da própria empresa). O autoteste
(python -m lynx_api.coleta.autoteste) confere cada site com ela e com um apelido que não existe.
Site que falhar no autoteste sai da lista: regra errada vira falso positivo na investigação.

Redes que só mostram perfil com login (Instagram, Facebook, LinkedIn, X, TikTok) não estão aqui:
elas entram pela captura assistida. Também ficaram de fora os sites que respondem com desafio
anti-robô ou recusam acesso automatizado (Medium, Tumblr, PyPI, npm, Last.fm, Lichess, Letterboxd,
Flickr, Hacker News) e os que montam a página por JavaScript e respondem igual pra qualquer
apelido (Kaggle, Internet Archive). Contornar bloqueio está fora do escopo.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Site:
    nome: str
    categoria: str
    url: str  # página do perfil, com {u}
    regra: str = "status"
    texto: str = ""
    sonda: str = ""  # endereço consultado, quando diferente do perfil
    exemplo: str = ""
    padrao: str = r"^[A-Za-z0-9_.-]{1,40}$"

    def endereco_do_perfil(self, apelido: str) -> str:
        return self.url.format(u=apelido)

    def endereco_da_sonda(self, apelido: str) -> str:
        return (self.sonda or self.url).format(u=apelido)


SITES: list[Site] = [
    # Código e tecnologia
    Site("GitHub", "código", "https://github.com/{u}", exemplo="github", padrao=r"^[A-Za-z0-9-]{1,39}$"),
    Site("Codeberg", "código", "https://codeberg.org/{u}", exemplo="forgejo"),
    Site("Docker Hub", "código", "https://hub.docker.com/u/{u}", sonda="https://hub.docker.com/v2/users/{u}/", exemplo="docker"),
    Site("Hugging Face", "código", "https://huggingface.co/{u}", exemplo="google"),
    Site("Keybase", "código", "https://keybase.io/{u}", exemplo="chris"),
    Site("DEV", "código", "https://dev.to/{u}", exemplo="ben"),
    # Redes abertas
    Site("Mastodon (mastodon.social)", "rede", "https://mastodon.social/@{u}", exemplo="Mastodon"),
    Site(
        "Bluesky",
        "rede",
        "https://bsky.app/profile/{u}.bsky.social",
        sonda="https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor={u}.bsky.social",
        exemplo="atproto",
    ),
    Site("Telegram", "rede", "https://t.me/{u}", regra="texto_presente", texto="tgme_page_extra", exemplo="telegram", padrao=r"^[A-Za-z][A-Za-z0-9_]{4,31}$"),
    Site("Gravatar", "rede", "https://gravatar.com/{u}", exemplo="beau"),
    Site("Linktree", "rede", "https://linktr.ee/{u}", exemplo="linktree"),
    Site("About.me", "rede", "https://about.me/{u}", exemplo="tony"),
    # Conteúdo e mídia
    Site("YouTube", "mídia", "https://www.youtube.com/@{u}", exemplo="YouTube"),
    Site("SoundCloud", "mídia", "https://soundcloud.com/{u}", exemplo="soundcloud"),
    Site("Blogger", "mídia", "https://{u}.blogspot.com", exemplo="googleblog", padrao=r"^[A-Za-z0-9-]{1,40}$"),
    Site("Dribbble", "mídia", "https://dribbble.com/{u}", exemplo="dribbble"),
    Site("Speaker Deck", "mídia", "https://speakerdeck.com/{u}", exemplo="holman"),
    Site("Pastebin", "mídia", "https://pastebin.com/u/{u}", exemplo="admin"),
    # Hobbies
    Site("Steam", "hobby", "https://steamcommunity.com/id/{u}", regra="texto_ausente", texto="error_ctn", exemplo="gabelogannewell"),
    Site("Chess.com", "hobby", "https://www.chess.com/member/{u}", exemplo="hikaru"),
    Site("Patreon", "hobby", "https://www.patreon.com/{u}", exemplo="patreon"),
]
