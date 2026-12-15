"""Interface que todo coletor de portal implementa."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, ClassVar

from imovelspy.models import BuscaConfig, Listing


class Site(ABC):
    """Um portal. `search` busca anúncios crus; `normalize` converte um cru em `Listing`.

    O coletor recebe a sessão HTTP pronta (com pausas, teto e freio de emergência)
    e nunca cria a sua.
    """

    name: ClassVar[str]

    def __init__(self, sessao: Any):
        self.sessao = sessao

    @abstractmethod
    def search(self, busca: BuscaConfig) -> list[dict[str, Any]]:
        """Busca anúncios, mais recentes primeiro, respeitando os limites da config."""

    @abstractmethod
    def normalize(self, raw: dict[str, Any]) -> Listing:
        """Converte um anúncio cru em `Listing`. Nunca copia dado pessoal do anunciante."""
