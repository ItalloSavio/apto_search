"""Registro dos coletores. Cada fase que cria um portal acrescenta aqui."""

from imovelspy.sites.base import ErroSchema, Site
from imovelspy.sites.zap import Zap

SITES: dict[str, type[Site]] = {Zap.name: Zap}

__all__ = ["SITES", "ErroSchema", "Site"]
