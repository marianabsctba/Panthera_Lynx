"""Entidades extraídas do texto coletado.

Só o que serve a defesa e a inteligência de ameaças: e-mails, domínios, contas citadas,
carteiras de criptomoeda e IPs públicos. Telefone e documento não são extraídos.
Carteira de Bitcoin passa pela verificação do dígito (base58check ou bech32): sequência
que só parece carteira não entra.
"""

import hashlib
import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

# Sem "@" antes: @usuario@instancia é conta do fediverso, não e-mail.
EMAIL = re.compile(r"(?<![\w.+@-])[A-Za-z0-9._%+-]{1,64}@(?:[A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,24}\b")
URL = re.compile(r"\bhttps?://[^\s<>\"'()\[\]{}]+", re.IGNORECASE)
TELEGRAM = re.compile(r"(?:https?://)?(?:t\.me|telegram\.me)/(?:s/)?([A-Za-z][A-Za-z0-9_]{4,31})\b", re.IGNORECASE)
FEDIVERSO = re.compile(r"(?<![\w@])@([A-Za-z0-9_]{1,30})@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,24})\b")
BTC_LEGADO = re.compile(r"\b[13][1-9A-HJ-NP-Za-km-z]{25,34}\b")
BTC_BECH32 = re.compile(r"\bbc1[ac-hj-np-z02-9]{11,71}\b", re.IGNORECASE)
ETH = re.compile(r"\b0x[a-fA-F0-9]{40}\b")
XMR = re.compile(r"\b4[0-9AB][1-9A-HJ-NP-Za-km-z]{93}\b")
IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

# Domínios de infraestrutura que aparecem em todo lugar e só poluem o grafo.
RUIDO = {"t.me", "telegram.me", "telegram.org", "bsky.app", "bsky.social", "cdn.bsky.app", "mastodon.social", "files.mastodon.social", "youtube.com", "youtu.be", "google.com", "bit.ly"}
SUFIXOS_COMPOSTOS = {"com.br", "org.br", "gov.br", "net.br", "edu.br", "co.uk", "org.uk", "com.au", "co.jp", "com.ar", "com.mx"}

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


@dataclass(frozen=True)
class Entidade:
    tipo: str  # email, dominio, telegram, fediverso, carteira_btc, carteira_eth, carteira_xmr, ip
    valor: str


def dominio_registravel(host: str) -> str:
    host = host.lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    partes = host.split(".")
    if len(partes) >= 3 and ".".join(partes[-2:]) in SUFIXOS_COMPOSTOS:
        return ".".join(partes[-3:])
    return ".".join(partes[-2:]) if len(partes) >= 2 else host


def _base58check(s: str) -> bool:
    n = 0
    for c in s:
        i = _B58.find(c)
        if i < 0:
            return False
        n = n * 58 + i
    zeros = len(s) - len(s.lstrip("1"))
    corpo = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    dados = b"\x00" * zeros + corpo
    if len(dados) != 25:
        return False
    return hashlib.sha256(hashlib.sha256(dados[:-4]).digest()).digest()[:4] == dados[-4:]


def _bech32(s: str) -> bool:
    s = s.lower()
    hrp, _, resto = s.rpartition("1")
    if hrp != "bc" or len(resto) < 7 or any(c not in _B32 for c in resto):
        return False
    valores = [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp] + [_B32.index(c) for c in resto]
    gerador = [0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3]
    chk = 1
    for v in valores:
        topo = chk >> 25
        chk = (chk & 0x1FFFFFF) << 5 ^ v
        for i in range(5):
            chk ^= gerador[i] if (topo >> i) & 1 else 0
    return chk in (1, 0x2BC830A3)  # bech32 (segwit v0) e bech32m (taproot)


def extrair(texto: str, urls_extras: list[str] | None = None) -> list[Entidade]:
    """Devolve entidades únicas, na ordem em que aparecem."""
    achadas: dict[Entidade, None] = {}

    def add(tipo: str, valor: str) -> None:
        achadas.setdefault(Entidade(tipo, valor), None)

    for m in EMAIL.finditer(texto):
        email = m.group(0).lower()
        add("email", email)
    for m in TELEGRAM.finditer(texto):
        add("telegram", m.group(1).lower())
    for m in FEDIVERSO.finditer(texto):
        add("fediverso", f"{m.group(1).lower()}@{m.group(2).lower()}")
    for u in [m.group(0).rstrip(".,;:!?") for m in URL.finditer(texto)] + (urls_extras or []):
        host = urlsplit(u).hostname or ""
        if host and not IPV4.fullmatch(host):
            d = dominio_registravel(host)
            if d not in RUIDO and "." in d:
                add("dominio", d)
    for m in BTC_BECH32.finditer(texto):
        if _bech32(m.group(0)):
            add("carteira_btc", m.group(0).lower())
    for m in BTC_LEGADO.finditer(texto):
        if _base58check(m.group(0)):
            add("carteira_btc", m.group(0))
    for m in ETH.finditer(texto):
        add("carteira_eth", m.group(0).lower())
    for m in XMR.finditer(texto):
        add("carteira_xmr", m.group(0))
    for m in IPV4.finditer(texto):
        try:
            ip = ipaddress.ip_address(m.group(0))
        except ValueError:
            continue
        if ip.is_global:
            add("ip", str(ip))
    return list(achadas)
