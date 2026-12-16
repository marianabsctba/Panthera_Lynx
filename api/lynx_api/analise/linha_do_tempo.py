"""Linha do tempo do alvo e padrão de horário das publicações.

Cada evento diz de onde vem a data:
- publicada: a data que a própria rede mostra na publicação;
- vista: a primeira vez que o Lynx viu (conta, resultado de busca), não quando aquilo surgiu;
- capturada: a hora do navegador do operador na captura assistida.

O padrão de horário usa só datas "publicada", as únicas que dizem algo sobre o alvo.
Ele não é calculado para pessoa: hábito de horário de alguém é rotina, e rotina de pessoa
fica fora do Lynx.
"""

from collections import Counter
from datetime import datetime, timezone

from ..modelos import Achado, Alvo, Captura, Modo

MAXIMO_DE_EVENTOS = 3000
MINIMO_PARA_ESTIMAR = 30
JANELA_DE_SILENCIO = 6  # horas seguidas em que um grupo costuma estar dormindo
MEIO_DO_SILENCIO_LOCAL = 4  # o meio da madrugada de quem publica, por volta de 4h


def _data(valor) -> datetime | None:
    if isinstance(valor, datetime):
        d = valor
    elif isinstance(valor, str) and valor:
        try:
            d = datetime.fromisoformat(valor.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def eventos(achados: list[Achado], capturas: list[Captura]) -> list[dict]:
    lista = []
    for a in achados:
        publicada = _data(a.dados.get("publicada_em")) if a.tipo == "publicacao" else None
        lista.append(
            {
                "quando": (publicada or _data(a.primeira_vez)).isoformat(),
                "precisao": "publicada" if publicada else "vista",
                "tipo": a.tipo,
                "fonte": a.fonte,
                "conta": a.dados.get("conta") or a.dados.get("apelido") or "",
                "titulo": a.titulo,
                "trecho": a.trecho[:600],
                "url": a.url,
                "achado_id": a.id,
            }
        )
    for c in capturas:
        lista.append(
            {
                "quando": _data(c.capturada_em).isoformat(),
                "precisao": "capturada",
                "tipo": "captura",
                "fonte": "Captura assistida",
                "conta": "",
                "titulo": c.titulo,
                "trecho": (c.nota + ("\n\n" + c.texto_selecionado if c.texto_selecionado else ""))[:600],
                "url": c.url,
                "captura_id": c.id,
            }
        )
    lista.sort(key=lambda e: e["quando"], reverse=True)
    return lista[:MAXIMO_DE_EVENTOS]


def estimar_fuso(horas_utc: list[int]) -> dict:
    """Procura as 6 horas seguidas com menos publicações e supõe que ali é madrugada local.

    É hipótese de trabalho, como em qualquer análise de padrão de horário: bot agendado,
    equipe espalhada em fusos e turno noturno enganam o cálculo.
    """
    total = len(horas_utc)
    if total < MINIMO_PARA_ESTIMAR:
        return {"fuso": None, "confianca": "insuficiente", "amostras": total}
    por_hora = Counter(horas_utc)
    contagem = [por_hora.get(h, 0) for h in range(24)]
    somas = [sum(contagem[(s + i) % 24] for i in range(JANELA_DE_SILENCIO)) for s in range(24)]
    menor = min(somas)
    # Se o silêncio dura mais de 6 horas, várias janelas empatam: vale o meio da sequência mais longa.
    empatadas = [s for s in range(24) if somas[s] == menor]
    sequencias: list[list[int]] = []
    for s in empatadas:
        if sequencias and (sequencias[-1][-1] + 1) % 24 == s:
            sequencias[-1].append(s)
        else:
            sequencias.append([s])
    if len(sequencias) > 1 and (sequencias[-1][-1] + 1) % 24 == sequencias[0][0]:
        sequencias[0] = sequencias.pop() + sequencias[0]
    maior = max(sequencias, key=len)
    inicio = maior[(len(maior) - 1) // 2]
    meio = (inicio + JANELA_DE_SILENCIO // 2) % 24
    fuso = (MEIO_DO_SILENCIO_LOCAL - meio) % 24
    if fuso > 14:
        fuso -= 24
    parcela = somas[inicio] / total
    # Seis horas de 24 são 25% do dia: quanto menos sobra na janela, mais nítido o padrão.
    # Poucas amostras deixam buracos por acaso: confiança alta pede volume, além de silêncio nítido.
    if parcela <= 0.03 and total >= 200:
        confianca = "alta"
    elif parcela <= 0.08 and total >= 60:
        confianca = "media"
    else:
        confianca = "baixa"
    return {"fuso": fuso, "confianca": confianca, "amostras": total, "silencio_utc": [inicio, (inicio + JANELA_DE_SILENCIO) % 24], "parcela_no_silencio": round(parcela, 3)}


def padrao_de_horario(alvo: Alvo, lista: list[dict]) -> dict:
    if alvo.modo == Modo.pessoa:
        return {"disponivel": False, "motivo": "Padrão de horário não é calculado para pessoa: hábito de horário é rotina, e rotina de pessoa fica fora do Lynx."}
    publicadas = [e for e in lista if e["precisao"] == "publicada"]
    por_conta: dict[str, list[int]] = {}
    for e in publicadas:
        por_conta.setdefault(f"{e['fonte']} {e['conta']}".strip(), []).append(_data(e["quando"]).astimezone(timezone.utc).hour)
    # Cada conta tem o próprio padrão: misturar contas de equipes diferentes apaga o silêncio de cada uma.
    estimativas = {conta: estimar_fuso(horas) for conta, horas in por_conta.items()}
    return {
        "disponivel": True,
        "horarios": [{"quando": e["quando"], "conta": f"{e['fonte']} {e['conta']}".strip()} for e in publicadas],
        "estimativas": estimativas,
        "contas": sorted(por_conta, key=lambda c: -len(por_conta[c])),
    }
