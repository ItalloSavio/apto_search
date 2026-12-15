"""Normalização de texto para comparar nomes (bairros, cidades)."""

from __future__ import annotations

import re
import unicodedata


def sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def normalizar(texto: str | None) -> str | None:
    """'Rodolfo Teófilo' -> 'rodolfo teofilo'; 'Pan-Americano' -> 'pan americano'.

    Sem acento, minúsculo, hífen vira espaço, espaços repetidos viram um.
    """
    if texto is None:
        return None
    t = sem_acento(texto).lower().replace("-", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t or None
