import enum
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .banco import Base


def agora() -> datetime:
    return datetime.now(timezone.utc)


class Modo(str, enum.Enum):
    pessoa = "pessoa"
    organizacao = "organizacao"
    ator = "ator"


class BaseLegal(str, enum.Enum):
    """Hipóteses da LGPD que fazem sentido para uma investigação de segurança."""

    consentimento = "consentimento"  # art. 7, I
    obrigacao_legal = "obrigacao_legal"  # art. 7, II
    exercicio_de_direitos = "exercicio_de_direitos"  # art. 7, VI
    legitimo_interesse = "legitimo_interesse"  # art. 7, IX
    prevencao_a_fraude = "prevencao_a_fraude"  # art. 11, II, g


class Operador(Base):
    __tablename__ = "operador"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    senha_hash: Mapped[str] = mapped_column(String(300))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class Sessao(Base):
    __tablename__ = "sessao"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    operador_id: Mapped[int] = mapped_column(ForeignKey("operador.id", ondelete="CASCADE"))
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Alvo(Base):
    __tablename__ = "alvo"
    # Número de alvo apagado nunca volta: senão o histórico da auditoria de dois alvos se mistura.
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    modo: Mapped[Modo] = mapped_column(Enum(Modo, native_enum=False, length=20))
    nome: Mapped[str] = mapped_column(String(200))
    # Apelidos, domínios, e-mails e endereços que os coletores vão usar.
    identificadores: Mapped[dict] = mapped_column(JSON, default=dict)
    finalidade: Mapped[str] = mapped_column(Text)
    base_legal: Mapped[BaseLegal] = mapped_column(Enum(BaseLegal, native_enum=False, length=30))
    # Termo de consentimento, relatório de impacto, ofício: onde está o papel que sustenta a base legal.
    evidencia_base_legal: Mapped[str] = mapped_column(Text, default="")
    monitoramento_continuo: Mapped[bool] = mapped_column(Boolean, default=False)
    retencao_dias: Mapped[int] = mapped_column(Integer)
    criado_por: Mapped[int] = mapped_column(ForeignKey("operador.id"))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EstadoDaColeta(str, enum.Enum):
    pendente = "pendente"
    em_andamento = "em_andamento"
    concluida = "concluida"
    falhou = "falhou"


class Coleta(Base):
    """Uma execução de um coletor sobre um alvo. A tabela é a própria fila: o trabalhador pega as pendentes."""

    __tablename__ = "coleta"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alvo_id: Mapped[int] = mapped_column(ForeignKey("alvo.id", ondelete="CASCADE"), index=True)
    coletor: Mapped[str] = mapped_column(String(40))
    estado: Mapped[EstadoDaColeta] = mapped_column(Enum(EstadoDaColeta, native_enum=False, length=20), default=EstadoDaColeta.pendente, index=True)
    pedida_por: Mapped[int | None] = mapped_column(ForeignKey("operador.id"), nullable=True)
    pedida_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    iniciada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    terminada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Contagens e avisos (site bloqueou, buscador pediu verificação), pra tela mostrar o que ficou de fora.
    resumo: Mapped[dict] = mapped_column(JSON, default=dict)
    erro: Mapped[str] = mapped_column(Text, default="")


class Achado(Base):
    """Algo encontrado em fonte aberta. Repetido em outra coleta, só atualiza quando foi visto pela última vez."""

    __tablename__ = "achado"
    __table_args__ = (UniqueConstraint("alvo_id", "coletor", "url", name="achado_unico"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alvo_id: Mapped[int] = mapped_column(ForeignKey("alvo.id", ondelete="CASCADE"), index=True)
    coleta_id: Mapped[int | None] = mapped_column(ForeignKey("coleta.id", ondelete="SET NULL"), nullable=True)
    coletor: Mapped[str] = mapped_column(String(40))
    tipo: Mapped[str] = mapped_column(String(30))  # conta, resultado_de_busca
    fonte: Mapped[str] = mapped_column(String(120))  # site ou buscador
    url: Mapped[str] = mapped_column(String(2000))
    titulo: Mapped[str] = mapped_column(String(500), default="")
    trecho: Mapped[str] = mapped_column(Text, default="")
    dados: Mapped[dict] = mapped_column(JSON, default=dict)
    # Hash do que foi visto: se a página mudar, a próxima coleta registra outro valor.
    hash_conteudo: Mapped[str] = mapped_column(String(64))
    primeira_vez: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    ultima_vez: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class ChaveDaExtensao(Base):
    """Chave que a extensão de captura usa. Só lista alvos e envia capturas; não abre a console."""

    __tablename__ = "chave_extensao"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    operador_id: Mapped[int] = mapped_column(ForeignKey("operador.id", ondelete="CASCADE"), index=True)
    hash: Mapped[str] = mapped_column(String(64), unique=True)
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    usada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revogada: Mapped[bool] = mapped_column(Boolean, default=False)


class Captura(Base):
    """O que o operador viu, navegando com a própria conta, gravado pela extensão: print da tela e HTML."""

    __tablename__ = "captura"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alvo_id: Mapped[int] = mapped_column(ForeignKey("alvo.id", ondelete="CASCADE"), index=True)
    operador_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    operador_nome: Mapped[str] = mapped_column(String(120))
    url: Mapped[str] = mapped_column(String(2000))
    titulo: Mapped[str] = mapped_column(String(500), default="")
    nota: Mapped[str] = mapped_column(Text, default="")
    texto_selecionado: Mapped[str] = mapped_column(Text, default="")
    # Relógio do navegador e do servidor: os dois ficam, a diferença também é informação.
    capturada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recebida_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    imagem_sha256: Mapped[str] = mapped_column(String(64))
    imagem_bytes: Mapped[int] = mapped_column(Integer)
    html_sha256: Mapped[str] = mapped_column(String(64))
    html_bytes: Mapped[int] = mapped_column(Integer)
    agente: Mapped[str] = mapped_column(String(400), default="")
    # Hash do conjunto (endereço, horários, hashes dos arquivos): sela a captura inteira.
    hash_manifesto: Mapped[str] = mapped_column(String(64))


class RegistroDeAuditoria(Base):
    """Só cresce. Cada linha guarda o hash da anterior: apagar ou alterar uma quebra a corrente."""

    __tablename__ = "auditoria"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    quando: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    # Sem chave estrangeira: o registro sobrevive ao operador e ao alvo.
    operador_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    operador_nome: Mapped[str] = mapped_column(String(120), default="sistema")
    acao: Mapped[str] = mapped_column(String(60))
    alvo_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detalhe: Mapped[dict] = mapped_column(JSON, default=dict)
    hash_anterior: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


class RegraDeAlerta(Base):
    """O que vigiar num alvo. Avaliada ao fim de cada coleta, sem IA: dá pra explicar por que disparou."""

    __tablename__ = "regra_alerta"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alvo_id: Mapped[int] = mapped_column(ForeignKey("alvo.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(30))
    parametro: Mapped[str] = mapped_column(String(200), default="")
    criada_por: Mapped[int | None] = mapped_column(Integer, nullable=True)
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class Alerta(Base):
    """Uma regra que disparou numa coleta, com as provas do que disparou."""

    __tablename__ = "alerta"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alvo_id: Mapped[int] = mapped_column(ForeignKey("alvo.id", ondelete="CASCADE"), index=True)
    regra_id: Mapped[int | None] = mapped_column(ForeignKey("regra_alerta.id", ondelete="SET NULL"), nullable=True)
    coleta_id: Mapped[int | None] = mapped_column(ForeignKey("coleta.id", ondelete="SET NULL"), nullable=True)
    tipo: Mapped[str] = mapped_column(String(30))
    titulo: Mapped[str] = mapped_column(String(300))
    # Cada item: texto, url da prova e o que mais ajudar a conferir.
    itens: Mapped[list] = mapped_column(JSON, default=list)
    total: Mapped[int] = mapped_column(Integer, default=0)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, index=True)
    lido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lido_por: Mapped[str] = mapped_column(String(120), default="")
