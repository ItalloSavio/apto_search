"""Leitura do `config/busca.yaml` e do `.env`."""

from __future__ import annotations

import os
from pathlib import Path

import yaml

from imovelspy.models import BuscaConfig

CONFIG_PADRAO = Path("config/busca.yaml")
DB_PADRAO = Path("data/apto.db")
PORTA_PADRAO = 8787


class ConfigInvalida(Exception):
    """O busca.yaml não existe ou não passou na validação."""


def carregar_busca(caminho: Path | str | None = None) -> BuscaConfig:
    """Lê e valida o busca.yaml. Caminho: argumento, `IMOVELSPY_CONFIG` ou o padrão."""
    caminho = Path(caminho or os.environ.get("IMOVELSPY_CONFIG") or CONFIG_PADRAO)
    if not caminho.exists():
        raise ConfigInvalida(f"config não encontrada: {caminho}")
    with caminho.open(encoding="utf-8") as f:
        dados = yaml.safe_load(f)
    if not isinstance(dados, dict):
        raise ConfigInvalida(f"{caminho} não é um mapa YAML")
    try:
        return BuscaConfig.model_validate(dados)
    except ValueError as e:  # pydantic.ValidationError herda de ValueError
        raise ConfigInvalida(f"{caminho} inválido:\n{e}") from e


def carregar_env(caminho: Path | str = ".env") -> None:
    """Carrega um .env simples (CHAVE=valor) sem sobrescrever variáveis já definidas.

    Evita depender de python-dotenv. Nunca imprime valores.
    """
    caminho = Path(caminho)
    if not caminho.exists():
        return
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        valor = valor.strip().strip('"').strip("'")
        os.environ.setdefault(chave.strip(), valor)


def caminho_db() -> Path:
    return Path(os.environ.get("IMOVELSPY_DB") or DB_PADRAO)


def porta_api() -> int:
    return int(os.environ.get("IMOVELSPY_PORT") or PORTA_PADRAO)
