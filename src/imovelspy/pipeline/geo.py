"""Distância entre coordenadas e bairro principal mais próximo."""

from __future__ import annotations

import math
from pathlib import Path

import yaml

RAIO_TERRA_KM = 6371.0
CENTROIDES_PADRAO = Path("config/bairros.yaml")

Centroides = dict[str, tuple[float, float]]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância em km sobre a esfera (erro < 0,5% nas distâncias de bairro)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat = p2 - p1
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    return 2 * RAIO_TERRA_KM * math.asin(math.sqrt(a))


def carregar_centroides(caminho: Path | str | None = None) -> Centroides:
    """Lê config/bairros.yaml: {bairro: (lat, lon)}."""
    caminho = Path(caminho or CENTROIDES_PADRAO)
    dados = yaml.safe_load(caminho.read_text(encoding="utf-8")) or {}
    return {nome: (float(v["lat"]), float(v["lon"])) for nome, v in dados["bairros"].items()}


def mais_proximo(lat: float, lon: float, centroides: Centroides) -> tuple[str, float] | None:
    """(bairro, distância em km) do centroide mais próximo, ou None sem centroides."""
    melhor = None
    for nome, (clat, clon) in centroides.items():
        d = haversine_km(lat, lon, clat, clon)
        if melhor is None or d < melhor[1]:
            melhor = (nome, d)
    return melhor
