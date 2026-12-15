"""Tipos do domínio, validados com pydantic.

`Listing` espelha a tabela `listings`; `BuscaConfig` espelha `config/busca.yaml`;
`SourceRun` espelha a tabela `source_runs`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

AnuncianteTipo = Literal["imobiliaria", "particular", "desconhecido"]


class Listing(BaseModel):
    """Um anúncio normalizado. Nunca guarda dado pessoal do anunciante (LGPD)."""

    model_config = ConfigDict(extra="forbid")

    id: str  # "<portal>:<id_portal>"
    portal: str
    url: str
    titulo: str | None = None
    bairro: str | None = None
    bairro_norm: str | None = None
    lat: float | None = None
    lon: float | None = None
    preco: float | None = None
    condominio: float | None = None  # por mês
    iptu: float | None = None  # por mês
    area_m2: float | None = None
    quartos: int | None = None
    banheiros: int | None = None
    vagas: int | None = None
    elevador: bool | None = None
    descricao: str | None = None
    fotos: list[str] = Field(default_factory=list)
    anunciante_tipo: AnuncianteTipo = "desconhecido"
    publicado_em: datetime | None = None  # data de publicação no portal
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    ativo: bool = True
    cluster_id: int | None = None

    @model_validator(mode="after")
    def _id_tem_prefixo_do_portal(self) -> Listing:
        if not self.id.startswith(f"{self.portal}:") or self.id == f"{self.portal}:":
            raise ValueError(f"id deve ser '<portal>:<id_portal>', veio {self.id!r}")
        return self


class SourceRun(BaseModel):
    """Uma passada de coleta em um portal."""

    id: int | None = None
    portal: str
    inicio: datetime
    fim: datetime | None = None
    itens: int = 0
    novos: int = 0
    requisicoes: int = 0
    carga_inicial: bool = False
    dry_run: bool = False
    bloqueio: str | None = None  # "403", "429" ou "captcha" quando o portal bloqueou
    erro: str | None = None


# --- Config (config/busca.yaml) ---------------------------------------------


class _Estrito(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Cidade(_Estrito):
    nome: str
    estado: str


class Filtros(_Estrito):
    preco_max: int = Field(gt=0)
    quartos_min: int = Field(ge=0)
    banheiros_min: int = Field(ge=0)
    vagas_min: int = Field(ge=0)
    elevador_obrigatorio: bool = False


class Bairros(_Estrito):
    principais: list[str] = Field(min_length=1)
    sinonimos: dict[str, str] = Field(default_factory=dict)
    arredores_por_nome: list[str] = Field(default_factory=list)
    raio_arredores_km: float = Field(gt=0)


Intervalo = tuple[float, float]


class Coleta(_Estrito):
    portais: list[str] = Field(min_length=1)
    ordenacao: Literal["mais_recentes"] = "mais_recentes"
    rodadas_por_dia_max: int = Field(ge=1, le=4)
    horarios: list[str] = Field(default_factory=list)
    paginas_por_rodada_max: int = Field(ge=1)
    paginas_carga_inicial_max: int = Field(ge=1)
    pausa_entre_paginas_s: Intervalo
    pausa_entre_portais_s: Intervalo
    requisicoes_por_dia_max: int = Field(ge=1)
    suspensao_bloqueio_h: float = Field(gt=0)
    timeout_s: float = Field(default=30, gt=0)
    rodadas_para_inativar: int = Field(default=3, ge=1)
    retries_rede: int = Field(default=2, ge=0, le=5)

    @field_validator("pausa_entre_paginas_s", "pausa_entre_portais_s")
    @classmethod
    def _intervalo_valido(cls, v: Intervalo) -> Intervalo:
        minimo, maximo = v
        if minimo < 0 or minimo > maximo:
            raise ValueError(f"intervalo de pausa inválido: {v}")
        return v

    @model_validator(mode="after")
    def _coerente(self) -> Coleta:
        if len(self.horarios) > self.rodadas_por_dia_max:
            raise ValueError("mais horários do que rodadas_por_dia_max")
        if len(set(self.portais)) != len(self.portais):
            raise ValueError("portal repetido em coleta.portais")
        return self


class BuscaConfig(_Estrito):
    cidade: Cidade
    negocio: Literal["venda"]
    tipo: Literal["apartamento"]
    filtros: Filtros
    bairros: Bairros
    coleta: Coleta
