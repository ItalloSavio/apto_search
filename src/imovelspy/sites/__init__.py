"""Registro dos coletores. Cada fase que cria um portal acrescenta aqui."""

from imovelspy.sites.base import Site

SITES: dict[str, type[Site]] = {}

__all__ = ["SITES", "Site"]
