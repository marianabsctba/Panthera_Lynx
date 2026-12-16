"""Relatório em PDF: capa preta com a marca, corpo branco para imprimir, rosa nos destaques.

Datas no fuso de Brasília (UTC-3, ou LYNX_FUSO_HORAS). Texto coletado entra escapado: o PDF nunca
interpreta marcação vinda de terceiros. Links só para endereços http e https.
"""

import os
from datetime import datetime, timedelta, timezone
from html import escape
from io import BytesIO
from pathlib import Path

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as canvas_mod
from reportlab.platypus import CondPageBreak, Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ESTATICO = Path(__file__).resolve().parent.parent / "estatico"
FUSO = timezone(timedelta(hours=float(os.environ.get("LYNX_FUSO_HORAS", "-3"))))

ROSA = colors.HexColor("#d6138a")
ROSA_CLARO = colors.HexColor("#ffd6ef")
PRETO = colors.HexColor("#111114")
CINZA = colors.HexColor("#6f6f77")
LINHA = colors.HexColor("#e4e4e8")
VERDE = colors.HexColor("#0a7d22")
VERMELHO = colors.HexColor("#c62828")

MAXIMO_DE_EVENTOS = 300
MAXIMO_DE_LIGACOES = 200
MAXIMO_DE_REGISTROS = 400

ACOES = {
    "alvo.criado": "Criou o alvo",
    "alvo.consultado": "Abriu a ficha",
    "alvo.apagado": "Apagou o alvo",
    "coleta.pedida": "Pediu coleta",
    "coleta.agendada": "Coleta automática agendada",
    "coleta.concluida": "Coleta concluída",
    "coleta.falhou": "Coleta falhou",
    "captura.recebida": "Captura recebida",
    "captura.baixada": "Baixou o HTML de captura",
    "grafo.exportado": "Exportou o grafo",
    "regra.criada": "Criou regra de alerta",
    "regra.apagada": "Apagou regra de alerta",
    "alerta.disparado": "Alerta disparado",
    "alerta.lido": "Marcou alerta como lido",
}
TIPOS_DE_ALERTA = {
    "palavra_chave": "Palavra-chave",
    "entidade_nova": "Entidade nova",
    "conta_nova": "Conta nova",
    "conta_sumiu": "Conta sumiu",
    "pico": "Pico de publicações",
    "cruzamento": "Em comum com outro alvo",
}
TIPOS_DE_NO = {"alvo": "Alvo", "conta": "Conta", "apelido": "Apelido", "email": "E-mail", "dominio": "Domínio", "carteira_btc": "Carteira BTC", "carteira_eth": "Carteira ETH", "carteira_xmr": "Carteira XMR", "ip": "IP"}
PRECISOES = {"publicada": "publicada", "vista": "vista", "capturada": "capturada"}
COLETORES = {"apelidos": "Apelidos", "buscador": "Buscador", "redes_abertas": "Redes abertas"}
ESTADOS = {"pendente": "Na fila", "em_andamento": "Rodando", "concluida": "Concluída", "falhou": "Falhou"}


# Fontes


def _primeira(candidatas: list[str]) -> str | None:
    return next((c for c in candidatas if c and Path(c).is_file()), None)


def _registrar_fontes() -> tuple[str, str]:
    """Fonte com acento e boa cobertura: DejaVu no Linux (Docker), Segoe UI ou Arial no Windows, Vera de reserva."""
    if "Corpo" in pdfmetrics.getRegisteredFontNames():
        return "Corpo", "Corpo-Negrito"
    import reportlab

    vera = Path(reportlab.__file__).parent / "fonts"
    normal = _primeira(
        [
            os.environ.get("LYNX_FONTE_PDF", ""),
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            str(vera / "Vera.ttf"),
        ]
    )
    negrito = _primeira(
        [
            os.environ.get("LYNX_FONTE_PDF_NEGRITO", ""),
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            str(vera / "VeraBd.ttf"),
        ]
    )
    pdfmetrics.registerFont(TTFont("Corpo", normal))
    pdfmetrics.registerFont(TTFont("Corpo-Negrito", negrito))
    pdfmetrics.registerFontFamily("Corpo", normal="Corpo", bold="Corpo-Negrito", italic="Corpo", boldItalic="Corpo-Negrito")
    pdfmetrics.registerFont(TTFont("Assinatura", str(ESTATICO / "fontes" / "MrDeHaviland-Regular.ttf")))
    return "Corpo", "Corpo-Negrito"


# Texto


def _data(iso: str | None, so_dia: bool = False) -> str:
    if not iso:
        return ""
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return str(iso)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    d = d.astimezone(FUSO)
    return d.strftime("%d/%m/%Y") if so_dia else d.strftime("%d/%m/%Y %H:%M")


def _t(texto, limite: int | None = None) -> str:
    """Escapa o que vem de fora e troca quebras de linha. Nada coletado é interpretado como marcação."""
    texto = "" if texto is None else str(texto)
    if limite and len(texto) > limite:
        texto = texto[: limite - 1] + "…"
    return escape(texto).replace("\n", "<br/>")


def _link(url: str, rotulo: str | None = None, limite: int = 70) -> str:
    rotulo = _t(rotulo if rotulo is not None else url.replace("https://", "").replace("http://", ""), limite)
    if not url.startswith(("https://", "http://")):
        return rotulo
    return f'<link href="{escape(url, quote=True)}" color="#d6138a">{rotulo}</link>'


class _Estilos:
    def __init__(self, corpo: str, negrito: str) -> None:
        base = dict(fontName=corpo, textColor=PRETO, alignment=TA_LEFT)
        self.corpo = ParagraphStyle("corpo", fontSize=9, leading=12.5, **base)
        self.pequeno = ParagraphStyle("pequeno", fontSize=7.5, leading=10, **base)
        self.cinza = ParagraphStyle("cinza", parent=self.pequeno, textColor=CINZA)
        self.mono = ParagraphStyle("mono", fontName="Courier", fontSize=7, leading=9, textColor=PRETO)
        self.h1 = ParagraphStyle("h1", fontName=negrito, fontSize=15, leading=19, textColor=PRETO, spaceBefore=4, spaceAfter=8)
        self.h2 = ParagraphStyle("h2", fontName=negrito, fontSize=10.5, leading=14, textColor=ROSA, spaceBefore=10, spaceAfter=4)
        self.celula = ParagraphStyle("celula", fontSize=7.5, leading=9.8, **base)
        self.cabeca = ParagraphStyle("cabeca", fontName=negrito, fontSize=7.5, leading=9.8, textColor=colors.white)


def _tabela(e: _Estilos, cabecalho: list[str], linhas: list[list], larguras: list[float]) -> Table:
    dados = [[Paragraph(c, e.cabeca) for c in cabecalho]] + [[c if not isinstance(c, str) else Paragraph(c, e.celula) for c in linha] for linha in linhas]
    t = Table(dados, colWidths=larguras, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), PRETO),
                ("LINEBELOW", (0, 0), (-1, 0), 1.2, ROSA),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f7f9")]),
                ("LINEBELOW", (0, 1), (-1, -1), 0.3, LINHA),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return t


def _ficha(e: _Estilos, pares: list[tuple[str, str]], largura: float) -> Table:
    t = Table([[Paragraph(k, e.cinza), Paragraph(v, e.corpo)] for k, v in pares], colWidths=[38 * mm, largura - 38 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.3, LINHA), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    return t


def _numeros(e: _Estilos, itens: list[tuple[str, int]], largura: float, negrito: str) -> Table:
    grande = ParagraphStyle("numero", fontName=negrito, fontSize=16, leading=20, textColor=ROSA)
    celulas = []
    for rotulo, n in itens:
        celulas.append([Paragraph(str(n), grande), Paragraph(rotulo, e.cinza)])
    t = Table([[c for c in celulas]], colWidths=[largura / len(itens)] * len(itens))
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.4, LINHA), ("INNERGRID", (0, 0), (-1, -1), 0.4, LINHA), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return t


def _histograma(eventos: list[dict], largura: float, corpo: str) -> Drawing | None:
    dias: dict[str, int] = {}
    for ev in eventos:
        k = _data(ev["quando"], so_dia=True)
        if k:
            dias[k] = dias.get(k, 0) + 1
    if len(dias) < 2:
        return None
    chaves = sorted(dias, key=lambda k: datetime.strptime(k, "%d/%m/%Y"))
    inicio, fim = datetime.strptime(chaves[0], "%d/%m/%Y"), datetime.strptime(chaves[-1], "%d/%m/%Y")
    total_dias = (fim - inicio).days + 1
    semanal = total_dias > 120
    passo = 7 if semanal else 1
    barras = []
    d = inicio - timedelta(days=inicio.weekday()) if semanal else inicio
    while d <= fim:
        n = sum(dias.get((d + timedelta(days=i)).strftime("%d/%m/%Y"), 0) for i in range(passo))
        barras.append((d, n))
        d += timedelta(days=passo)
    barras = barras[-160:]
    altura = 34 * mm
    base = 9
    desenho = Drawing(largura, altura)
    maximo = max(n for _, n in barras) or 1
    w = largura / len(barras)
    for i, (_, n) in enumerate(barras):
        if n:
            h = max(1.5, (n / maximo) * (altura - base - 12))
            desenho.add(Rect(i * w + w * 0.15, base, max(0.6, w * 0.7), h, fillColor=ROSA, strokeColor=None))
    desenho.add(Rect(0, base, largura, 0.4, fillColor=CINZA, strokeColor=None))
    desenho.add(String(0, 0, barras[0][0].strftime("%d/%m/%Y"), fontName=corpo, fontSize=6.5, fillColor=CINZA))
    desenho.add(String(largura, 0, barras[-1][0].strftime("%d/%m/%Y"), fontName=corpo, fontSize=6.5, fillColor=CINZA, textAnchor="end"))
    desenho.add(String(0, altura - 7, f"Eventos por {'semana' if semanal else 'dia'} · máximo {maximo}", fontName=corpo, fontSize=6.5, fillColor=CINZA))
    return desenho


# Páginas


class _ComTotal(canvas_mod.Canvas):
    """Canvas que sabe o total de páginas, para o rodapé dizer "página x de y"."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._paginas = []

    def showPage(self):
        self._paginas.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._paginas)
        for p in self._paginas:
            self.__dict__.update(p)
            self._rodape(total)
            super().showPage()
        super().save()

    def _rodape(self, total: int) -> None:
        if self._pageNumber == 1:
            return
        info = self._lynx
        largura, _ = A4
        self.setStrokeColor(ROSA)
        self.setLineWidth(1.2)
        self.line(18 * mm, 287 * mm, largura - 18 * mm, 287 * mm)
        self.setFont("Corpo-Negrito", 7.5)
        self.setFillColor(PRETO)
        self.drawString(18 * mm, 289.5 * mm, "PANTHERA LYNX")
        self.setFont("Corpo", 7.5)
        self.setFillColor(CINZA)
        self.drawRightString(largura - 18 * mm, 289.5 * mm, info["titulo"][:90])
        self.setStrokeColor(LINHA)
        self.setLineWidth(0.4)
        self.line(18 * mm, 14 * mm, largura - 18 * mm, 14 * mm)
        self.setFont("Corpo", 6.5)
        self.drawString(18 * mm, 10 * mm, f"Hash dos dados {info['hash']}")
        self.drawRightString(largura - 18 * mm, 10 * mm, f"Página {self._pageNumber} de {total}")
        self.setFont("Corpo", 6.5)
        self.drawString(18 * mm, 6.5 * mm, "Powered by")
        self.setFont("Assinatura", 13)
        self.setFillColor(ROSA)
        self.drawString(18 * mm + self.stringWidth("Powered by", "Corpo", 6.5) + 2.2 * mm, 5.8 * mm, "Mariana BS")


def _capa(c: canvas_mod.Canvas, dados: dict) -> None:
    largura, altura = A4
    c.saveState()
    c.setFillColor(PRETO)
    c.rect(0, 0, largura, altura, fill=1, stroke=0)
    # Faixa rosa metálica: tons do rosa em degraus, do escuro ao claro e de volta.
    tons = ["#850954", "#ad0d6f", "#d6138a", "#ff33ae", "#ff80cc", "#ff33ae", "#d6138a", "#ad0d6f", "#850954"]
    faixa = largura / len(tons)
    for i, t in enumerate(tons):
        c.setFillColor(colors.HexColor(t))
        c.rect(i * faixa, altura - 6 * mm, faixa + 0.5, 6 * mm, fill=1, stroke=0)
    c.drawImage(str(ESTATICO / "pantera.png"), 22 * mm, altura - 62 * mm, 34 * mm, 34 * mm, mask="auto")
    c.setFillColor(colors.white)
    c.setFont("Corpo-Negrito", 11)
    c.drawString(62 * mm, altura - 40 * mm, "PANTHERA LYNX")
    c.setFillColor(colors.HexColor("#c6c6cb"))
    c.setFont("Corpo", 9)
    c.drawString(62 * mm, altura - 46 * mm, "Investigação em fonte aberta")

    alvo = dados["alvo"]
    r = dados["relatorio"]
    c.setFillColor(colors.HexColor("#ff80cc"))
    c.setFont("Corpo", 10)
    c.drawString(22 * mm, altura - 100 * mm, "RELATÓRIO DO ALVO")
    c.setFillColor(colors.white)
    tamanho = 26 if len(alvo["nome"]) <= 32 else 18
    c.setFont("Corpo-Negrito", tamanho)
    nome = alvo["nome"] if len(alvo["nome"]) <= 60 else alvo["nome"][:59] + "…"
    c.drawString(22 * mm, altura - 113 * mm, nome)
    c.setFont("Corpo", 11)
    c.setFillColor(colors.HexColor("#c6c6cb"))
    c.drawString(22 * mm, altura - 122 * mm, f"{alvo['modo_rotulo']} · alvo {alvo['id']} · {alvo['base_legal_rotulo']}")

    y = 70 * mm
    linhas = [
        ("Gerado em", f"{_data(r['gerado_em'])} (UTC{FUSO.utcoffset(None).total_seconds() / 3600:+.0f})"),
        ("Gerado por", r["gerado_por"]),
        ("Hash dos dados", r["hash_dos_dados"]),
        ("Auditoria", "Corrente íntegra" if r["corrente_de_auditoria"]["integra"] else f"Corrente quebrada no registro {r['corrente_de_auditoria']['quebra_em']}"),
        ("Versão", r["versao"]),
    ]
    for rotulo, valor in linhas:
        c.setFillColor(colors.HexColor("#9b9ba3"))
        c.setFont("Corpo", 8)
        c.drawString(22 * mm, y, rotulo.upper())
        c.setFillColor(colors.white)
        c.setFont("Courier" if rotulo == "Hash dos dados" else "Corpo", 8.5 if rotulo == "Hash dos dados" else 10)
        c.drawString(62 * mm, y, valor)
        y -= 7.5 * mm
    c.setFillColor(colors.HexColor("#9b9ba3"))
    c.setFont("Corpo", 7.5)
    c.drawString(22 * mm, 22 * mm, "Documento de uso restrito. Contém dados coletados em fonte aberta sob a base legal indicada.")
    c.setFont("Corpo", 8)
    c.drawString(22 * mm, 12 * mm, "Powered by")
    c.setFont("Assinatura", 18)
    c.setFillColor(colors.HexColor("#ff80cc"))
    c.drawString(22 * mm + c.stringWidth("Powered by", "Corpo", 8) + 3 * mm, 11 * mm, "Mariana BS")
    c.restoreState()


def gerar(dados: dict, imagem_da_captura=None) -> bytes:
    """imagem_da_captura(captura) -> caminho do PNG ou None. Separado para o PDF não saber onde ficam os arquivos."""
    corpo, negrito = _registrar_fontes()
    e = _Estilos(corpo, negrito)
    alvo, r = dados["alvo"], dados["relatorio"]
    largura = A4[0] - 36 * mm
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=22 * mm,
        bottomMargin=20 * mm,
        title=f"Panthera Lynx, relatório do alvo {alvo['id']}",
        author=r["gerado_por"],
        subject=f"Hash dos dados {r['hash_dos_dados']}",
        creator="Panthera Lynx",
    )
    s: list = [PageBreak()]

    # 1. Cadastro
    s.append(Paragraph("Cadastro e base legal", e.h1))
    ident = alvo["identificadores"] or {}
    rotulos = {"apelidos": "Apelidos", "dominios": "Domínios", "emails": "E-mails", "enderecos": "Endereços públicos"}
    pares = [
        ("Nome", _t(alvo["nome"])),
        ("Modo", _t(alvo["modo_rotulo"])),
        ("Finalidade", _t(alvo["finalidade"])),
        ("Base legal", _t(alvo["base_legal_rotulo"])),
    ]
    if alvo["evidencia_base_legal"]:
        pares.append(("Evidência da base legal", _t(alvo["evidencia_base_legal"])))
    for k, rot in rotulos.items():
        if ident.get(k):
            pares.append((rot, "<br/>".join(_link(v) if k == "enderecos" else _t(v) for v in ident[k])))
    pares += [
        ("Monitoramento contínuo", "Sim" if alvo["monitoramento_continuo"] else "Não"),
        ("Retenção", f"{alvo['retencao_dias']} dias, apagado em {_data(alvo['expira_em'])}"),
        ("Criado por", f"{_t(alvo['criado_por'])} em {_data(alvo['criado_em'])}"),
    ]
    s.append(_ficha(e, pares, largura))

    # 2. Resumo
    pubs = sum(1 for a in dados["achados"] if a["tipo"] == "publicacao")
    contas = sum(1 for n in dados["grafo"]["nos"] if n["tipo"] == "conta")
    s.append(Paragraph("Resumo", e.h2))
    s.append(
        _numeros(
            e,
            [("achados", len(dados["achados"])), ("publicações", pubs), ("contas", contas), ("capturas", len(dados["capturas"])), ("alertas", len(dados["alertas"])), ("coletas", len(dados["coletas"]))],
            largura,
            negrito,
        )
    )

    # 3. Linha do tempo
    s.append(PageBreak())
    s.append(Paragraph("Linha do tempo", e.h1))
    s.append(
        Paragraph(
            "Cada evento diz de onde vem a data: <b>publicada</b> é a data que a rede mostra; <b>vista</b> é a primeira vez que o Lynx viu, não quando aquilo surgiu; <b>capturada</b> é o relógio do navegador do operador.",
            e.cinza,
        )
    )
    s.append(Spacer(1, 6))
    hist = _histograma(dados["linha_do_tempo"], largura, corpo)
    if hist:
        s.append(hist)
        s.append(Spacer(1, 6))
    eventos = dados["linha_do_tempo"][:MAXIMO_DE_EVENTOS]
    if eventos:
        s.append(
            _tabela(
                e,
                ["Data", "Origem da data", "Fonte e conta", "Conteúdo"],
                [[_data(ev["quando"]), PRECISOES.get(ev["precisao"], ev["precisao"]), f"{_t(ev['fonte'])}<br/><font color='#6f6f77'>{_t(ev['conta'], 40)}</font>", f"{_t(ev['titulo'] if ev['tipo'] != 'publicacao' else '', 120)}{'<br/>' if ev['titulo'] and ev['tipo'] != 'publicacao' else ''}{_t(ev['trecho'], 380)}<br/>{_link(ev['url'])}"] for ev in eventos],
                [24 * mm, 20 * mm, 32 * mm, largura - 76 * mm],
            )
        )
        if len(dados["linha_do_tempo"]) > MAXIMO_DE_EVENTOS:
            s.append(Paragraph(f"Mostrados os {MAXIMO_DE_EVENTOS} eventos mais recentes de {len(dados['linha_do_tempo'])}. A lista inteira está no JSON e no pacote CSV.", e.cinza))
    else:
        s.append(Paragraph("Nada coletado.", e.cinza))

    # 4. Padrão de horário
    s.append(CondPageBreak(60 * mm))
    s.append(Paragraph("Padrão de horário", e.h2))
    padrao = dados["padrao_de_horario"]
    if not padrao.get("disponivel"):
        s.append(Paragraph(_t(padrao.get("motivo", "")), e.corpo))
    elif not padrao.get("estimativas"):
        s.append(Paragraph("Sem publicações com data.", e.cinza))
    else:
        linhas = []
        confianca = {"alta": "alta", "media": "média", "baixa": "baixa", "insuficiente": "insuficiente"}
        for conta, est in padrao["estimativas"].items():
            fuso = "" if est.get("fuso") is None else f"UTC{est['fuso']:+d}"
            silencio = f"{est['silencio_utc'][0]}h a {est['silencio_utc'][1]}h UTC" if est.get("silencio_utc") else ""
            linhas.append([_t(conta), str(est["amostras"]), silencio, fuso, confianca.get(est["confianca"], est["confianca"])])
        s.append(_tabela(e, ["Conta", "Publicações", "Silêncio", "Fuso estimado", "Confiança"], linhas, [largura - 112 * mm, 22 * mm, 34 * mm, 28 * mm, 28 * mm]))
        s.append(Paragraph("O fuso é estimado pelo meio das seis horas seguidas com menos publicações, suposto como 4h locais. É hipótese de trabalho: publicação agendada, equipe em vários fusos e turno noturno enganam a conta. Confiança alta pede pelo menos 200 publicações.", e.cinza))

    # 5. Vínculos
    g = dados["grafo"]
    s.append(PageBreak())
    s.append(Paragraph("Vínculos", e.h1))
    if g.get("regra"):
        s.append(Paragraph(_t(g["regra"]), e.cinza))
    nos = {n["id"]: n for n in g["nos"]}
    contagem: dict[str, int] = {}
    for n in g["nos"]:
        if n["tipo"] != "alvo":
            contagem[n["tipo"]] = contagem.get(n["tipo"], 0) + 1
    if contagem:
        s.append(Paragraph(" · ".join(f"{TIPOS_DE_NO.get(t, t)}: {n}" for t, n in sorted(contagem.items(), key=lambda x: -x[1])) + f" · Ligações: {len(g['arestas'])}", e.corpo))
    pontes = sorted((n for n in g["nos"] if n.get("ponte")), key=lambda n: -n["ponte"])
    if pontes:
        s.append(Paragraph("Pontes: aparecem em mais de uma conta do alvo", e.h2))
        s.append(_tabela(e, ["Tipo", "Valor", "Contas"], [[TIPOS_DE_NO.get(n["tipo"], n["tipo"]), _t(n["rotulo"]), str(n["ponte"])] for n in pontes[:40]], [28 * mm, largura - 48 * mm, 20 * mm]))
    if g.get("cruzamentos"):
        s.append(Paragraph("Em comum com outros alvos", e.h2))
        s.append(
            _tabela(
                e,
                ["Alvo", "Em comum", "Itens"],
                [[_t(c["nome"]), str(c["total"]), _t(", ".join(i.split(":", 1)[1] for i in c["em_comum"][:20]), 400)] for c in g["cruzamentos"]],
                [45 * mm, 18 * mm, largura - 63 * mm],
            )
        )
    s.append(Paragraph("Ligações e provas", e.h2))
    arestas = sorted(g["arestas"], key=lambda a: (a["relacao"] != "cadastro", -a["peso"]))[:MAXIMO_DE_LIGACOES]
    if arestas:
        s.append(
            _tabela(
                e,
                ["De", "Relação", "Para", "Provas"],
                [
                    [_t(nos.get(a["de"], {}).get("rotulo", a["de"]), 60), _t(a["relacao"]), _t(nos.get(a["para"], {}).get("rotulo", a["para"]), 60), "<br/>".join(_link(p, limite=60) for p in a["provas"][:5]) + (f"<br/><font color='#6f6f77'>{a['peso']} ocorrências</font>" if a["peso"] > 5 else "") or "cadastro"]
                    for a in arestas
                ],
                [40 * mm, 24 * mm, 40 * mm, largura - 104 * mm],
            )
        )
    if len(g["arestas"]) > MAXIMO_DE_LIGACOES:
        s.append(Paragraph(f"Mostradas {MAXIMO_DE_LIGACOES} ligações de {len(g['arestas'])}. Todas estão no JSON e em ligacoes.csv.", e.cinza))

    # 6. Alertas
    s.append(CondPageBreak(50 * mm))
    s.append(Paragraph("Alertas", e.h2))
    if dados["regras"]:
        s.append(Paragraph("Regras: " + _t(", ".join(TIPOS_DE_ALERTA.get(r_["tipo"], r_["tipo"]) + (f" “{r_['parametro']}”" if r_["parametro"] else "") for r_ in dados["regras"])), e.cinza))
    if not dados["alertas"]:
        s.append(Paragraph("Nenhum alerta.", e.cinza))
    for a in dados["alertas"]:
        bloco = [Paragraph(f"<b>{_t(TIPOS_DE_ALERTA.get(a['tipo'], a['tipo']))}</b> · {_data(a['criado_em'])} · {_t(a['titulo'])}" + (f" · lido por {_t(a['lido_por'])}" if a["lido_em"] else " · não lido"), e.corpo)]
        bloco += [Paragraph(f"• {_t(' '.join(i['texto'].split()), 220)} {_link(i['url'], 'prova')}", e.pequeno) for i in a["itens"][:10]]
        if len(a["itens"]) > 10:
            bloco.append(Paragraph(f"e mais {a['total'] - 10}.", e.cinza))
        bloco.append(Spacer(1, 4))
        s.append(KeepTogether(bloco))

    # 7. Capturas
    if dados["capturas"]:
        s.append(PageBreak())
        s.append(Paragraph("Capturas assistidas", e.h1))
        s.append(Paragraph("Gravadas pela extensão a partir do que o operador via com a própria conta. Os hashes foram conferidos de novo contra os arquivos guardados no momento deste relatório.", e.cinza))
        for c in dados["capturas"]:
            ok = c["conferencia"]
            selo = "Íntegra" if all(ok.values()) else "Alterada: " + ", ".join(k for k, v in ok.items() if not v)
            bloco = [
                Paragraph(f"Captura {c['id']} · {_t(c['titulo'] or c['url'], 90)}", e.h2),
                _ficha(
                    e,
                    [
                        ("Endereço", _link(c["url"], limite=110)),
                        ("Operador", _t(c["operador"])),
                        ("Capturada em", f"{_data(c['capturada_em'])} (navegador) · recebida em {_data(c['recebida_em'])} (servidor)"),
                        ("Nota", _t(c["nota"]) or "<font color='#6f6f77'>sem nota</font>"),
                        ("Print (SHA-256)", f"<font name='Courier' size='7'>{c['imagem_sha256']}</font>"),
                        ("HTML (SHA-256)", f"<font name='Courier' size='7'>{c['html_sha256']}</font>"),
                        ("Selo", f"<font name='Courier' size='7'>{c['hash_manifesto']}</font>"),
                        ("Conferência", f"<font color='{'#0a7d22' if all(ok.values()) else '#c62828'}'><b>{selo}</b></font>"),
                    ],
                    largura,
                ),
            ]
            if c["texto_selecionado"]:
                bloco.append(Paragraph(f"<b>Texto selecionado:</b> {_t(c['texto_selecionado'], 800)}", e.pequeno))
            caminho = imagem_da_captura(c) if imagem_da_captura else None
            if caminho and ok["imagem"]:
                img = Image(str(caminho))
                proporcao = img.imageHeight / img.imageWidth
                w = min(largura, 150 * mm)
                img.drawWidth, img.drawHeight = w, min(w * proporcao, 150 * mm)
                if img.drawHeight < w * proporcao:
                    img.drawWidth = img.drawHeight / proporcao
                bloco += [Spacer(1, 4), img]
            s.append(KeepTogether(bloco[:2]))
            s += bloco[2:]
            s.append(Spacer(1, 8))

    # 8. Coletas
    s.append(PageBreak())
    s.append(Paragraph("Coletas", e.h1))
    if dados["coletas"]:
        linhas = []
        for c in dados["coletas"][-MAXIMO_DE_EVENTOS:]:
            res = c["resumo"] or {}
            detalhe = f"{res.get('novos', 0)} novos, {res.get('vistos_de_novo', 0)} vistos de novo" if c["estado"] == "concluida" else _t(c["erro"], 200)
            avisos = res.get("avisos") or []
            if avisos:
                detalhe += "<br/><font color='#6f6f77'>" + _t("; ".join(map(str, avisos)), 300) + "</font>"
            linhas.append([str(c["id"]), _data(c["pedida_em"]), COLETORES.get(c["coletor"], c["coletor"]) + (" (automática)" if c["automatica"] else ""), ESTADOS.get(c["estado"], c["estado"]), detalhe])
        s.append(_tabela(e, ["#", "Pedida em", "Coletor", "Estado", "Resultado"], linhas, [10 * mm, 24 * mm, 34 * mm, 20 * mm, largura - 88 * mm]))
    else:
        s.append(Paragraph("Nenhuma coleta.", e.cinza))

    # 9. Auditoria
    s.append(Paragraph("Histórico do alvo na auditoria", e.h2))
    corrente = r["corrente_de_auditoria"]
    s.append(
        Paragraph(
            f"Cada registro guarda o hash do anterior. Na geração deste relatório a corrente inteira foi refeita: <b>{'íntegra' if corrente['integra'] else 'quebrada no registro ' + str(corrente['quebra_em'])}</b>, {corrente['registros']} registros.",
            e.cinza,
        )
    )
    regs = dados["auditoria"][-MAXIMO_DE_REGISTROS:]
    s.append(
        _tabela(
            e,
            ["#", "Quando", "Quem", "Ação", "Hash"],
            [[str(x["id"]), _data(x["quando"]), _t(x["operador"]), _t(ACOES.get(x["acao"], x["acao"])), f"<font name='Courier' size='6'>{x['hash'][:32]}<br/>{x['hash'][32:]}</font>"] for x in regs],
            [12 * mm, 24 * mm, 30 * mm, largura - 112 * mm, 46 * mm],
        )
    )

    # 10. Método
    s.append(PageBreak())
    s.append(Paragraph("Método e limites", e.h1))
    notas = [
        "Coleta só em fonte aberta, sem login, sem conta falsa e sem burlar bloqueio. O que exige login entra apenas por captura assistida, com o operador navegando com a própria conta.",
        "Conta com o mesmo apelido em outro site não prova que é da mesma pessoa ou do mesmo grupo. Contas achadas só pelo apelido estão marcadas como tal.",
        "Entidades (e-mails, domínios, carteiras, IPs, contas citadas) são extraídas do texto por regra. Carteira de Bitcoin só entra com dígito verificador válido. Telefone e documento não são extraídos.",
        "Para alvo do modo pessoa, o grafo traz só o cadastro e as contas da própria pessoa, sem nada citado nas publicações, sem cruzamento com outros alvos e sem padrão de horário.",
        "Alertas são regras fixas, sem inteligência artificial. Regras que comparam com o passado só valem a partir da segunda coleta.",
        f"O hash dos dados (SHA-256 do conteúdo em JSON canônico, sem o cabeçalho de geração) é o mesmo neste PDF, no JSON e no pacote CSV gerados a partir do mesmo estado do alvo: <font name='Courier' size='7.5'>{r['hash_dos_dados']}</font>.",
        "O hash deste arquivo PDF fica registrado na auditoria do Lynx no momento da geração. Para conferir uma cópia, use Conferir relatório na tela de auditoria: o arquivo é lido no navegador e só o hash é enviado.",
    ]
    for n in notas:
        s.append(Paragraph(f"• {n}", e.corpo))
        s.append(Spacer(1, 3))

    def primeira(c, _doc):
        _capa(c, dados)

    def demais(c, _doc):
        c._lynx = {"titulo": f"Alvo {alvo['id']} · {alvo['nome']}", "hash": r["hash_dos_dados"]}

    def primeira_e_info(c, d):
        c._lynx = {"titulo": f"Alvo {alvo['id']} · {alvo['nome']}", "hash": r["hash_dos_dados"]}
        primeira(c, d)

    doc.build(s, onFirstPage=primeira_e_info, onLaterPages=demais, canvasmaker=_ComTotal)
    return buf.getvalue()
