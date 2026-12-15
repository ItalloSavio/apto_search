"""Interface que todo coletor de portal implementa."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, ClassVar

from imovelspy.models import BuscaConfig, Listing


class ErroSchema(Exception):
    """A resposta do portal não tem o formato esperado (o portal mudou o JSON/HTML)."""


class Site(ABC):
    """Um portal.

    - `search(busca, pagina)` faz **uma** requisição e devolve os anúncios crus daquela
      página, mais recentes primeiro. Quem decide quantas páginas buscar é a rodada
      (`imovelspy.coleta`), porque a regra de paginação é a mesma para todo portal.
    - `normalize(raw)` converte um anúncio cru em `Listing`. Campo ausente vira None;
      nunca copia dado pessoal do anunciante.

    O coletor recebe a sessão HTTP pronta (pausas, teto e freio de emergência) e nunca
    cria a sua.
    """

    name: ClassVar[str]
    por_pagina: ClassVar[int]

    def __init__(self, sessao: Any):
        self.sessao = sessao

    @abstractmethod
    def search(self, busca: BuscaConfig, pagina: int = 0) -> list[dict[str, Any]]:
        """Busca a página `pagina` (0 = mais recentes). Levanta `ErroSchema` se o formato mudou."""

    @abstractmethod
    def normalize(self, raw: dict[str, Any]) -> Listing:
        """Converte um anúncio cru em `Listing`."""
