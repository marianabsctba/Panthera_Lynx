from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import config
from .modelos import BaseLegal, Modo


class Identificadores(BaseModel):
    apelidos: list[str] = Field(default_factory=list, max_length=50)
    dominios: list[str] = Field(default_factory=list, max_length=50)
    emails: list[str] = Field(default_factory=list, max_length=50)
    enderecos: list[str] = Field(default_factory=list, max_length=50, description="URLs de perfis ou canais públicos")

    @field_validator("apelidos", "dominios", "emails", "enderecos")
    @classmethod
    def _limpar(cls, valores: list[str]) -> list[str]:
        vistos: list[str] = []
        for v in (x.strip() for x in valores):
            if v and v not in vistos:
                if len(v) > 300:
                    raise ValueError("Identificador longo demais.")
                vistos.append(v)
        return vistos


class NovoAlvo(BaseModel):
    modo: Modo
    nome: str = Field(min_length=2, max_length=200)
    identificadores: Identificadores = Field(default_factory=Identificadores)
    finalidade: str = Field(min_length=20, max_length=2000)
    base_legal: BaseLegal
    evidencia_base_legal: str = Field(default="", max_length=2000)
    monitoramento_continuo: bool = False
    retencao_dias: int = Field(default=config.RETENCAO_PADRAO_DIAS, ge=1, le=config.RETENCAO_MAXIMA_DIAS)

    @model_validator(mode="after")
    def _regras_por_modo(self):
        if self.modo == Modo.pessoa:
            # Investigar uma pessoa física exige o papel que sustenta isso: termo, relatório de impacto ou ofício.
            if len(self.evidencia_base_legal.strip()) < 10:
                raise ValueError("Para pessoa, informe onde está a evidência da base legal (termo de consentimento, relatório de impacto ou ofício).")
            # Acompanhar uma pessoa ao longo do tempo só com o consentimento dela.
            if self.monitoramento_continuo and self.base_legal != BaseLegal.consentimento:
                raise ValueError("Monitoramento contínuo de pessoa só com consentimento.")
        if self.base_legal == BaseLegal.consentimento and len(self.evidencia_base_legal.strip()) < 10:
            raise ValueError("Consentimento precisa de referência ao termo assinado.")
        return self


class AlvoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    modo: Modo
    nome: str
    identificadores: dict
    finalidade: str
    base_legal: BaseLegal
    evidencia_base_legal: str
    monitoramento_continuo: bool
    retencao_dias: int
    criado_por: int
    criado_em: datetime
    expira_em: datetime


class Entrada(BaseModel):
    email: str = Field(max_length=200)
    senha: str = Field(max_length=200)


class OperadorSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    email: str


class RegistroSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    quando: datetime
    operador_nome: str
    acao: str
    alvo_id: int | None
    detalhe: dict
    hash: str
