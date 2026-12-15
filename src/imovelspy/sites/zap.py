"""Coletor do ZAP Imóveis pela glue-api (a mesma API que o site usa).

O VivaReal não é coletado: a glue-api devolve os mesmos anúncios para os dois
portais (ADR 0001 e 0002).

Formato da resposta (Fase 0): `search.result.listings[]`, cada item com
`listing` (dados do imóvel), `account` (anunciante: nunca copiamos), `medias`
(fotos) e `link` (URL relativa e título).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, ClassVar

from imovelspy.models import BuscaConfig, Listing
from imovelspy.sites.base import ErroSchema, Site
from imovelspy.texto import normalizar, sem_acento

URL_API = "https://glue-api.zapimoveis.com.br/v2/listings"
URL_SITE = "https://www.zapimoveis.com.br"

HEADERS = {
    "accept": "application/json",
    "x-domain": ".zapimoveis.com.br",
    "origin": URL_SITE,
    "referer": URL_SITE + "/",
}

NEGOCIO = {"venda": "SALE"}
TIPO = {"apartamento": "APARTMENT"}

# contractType do anúncio -> nosso anunciante_tipo. Na Fase 0 só apareceu
# REAL_ESTATE; OWNER é o valor do anunciante pessoa física na glue-api.
ANUNCIANTE = {"REAL_ESTATE": "imobiliaria", "OWNER": "particular"}

# Tamanho das fotos: a glue-api devolve um modelo de URL com marcadores.
FOTO = {"{action}": "fit-in", "{width}": "870", "{height}": "653", "{description}": "foto"}


# --- leitura tolerante --------------------------------------------------------
# O JSON muda entre deploys: campo some, vira lista, muda de nome. Cada leitura
# tenta os nomes conhecidos e devolve None em vez de quebrar.


def _primeiro(d: dict[str, Any], *nomes: str) -> Any:
    for nome in nomes:
        v = d.get(nome)
        if v not in (None, "", [], {}):
            return v
    return None


def _escalar(v: Any) -> Any:
    """[2] -> 2; [] -> None; 2 -> 2. A glue-api manda quartos/área como lista."""
    if isinstance(v, list):
        return v[0] if v else None
    return v


def _num(v: Any) -> float | None:
    v = _escalar(v)
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int | float):
        return float(v)
    try:
        return float(str(v).replace(".", "").replace(",", ".")) if "," in str(v) else float(v)
    except (TypeError, ValueError):
        return None


def _int(v: Any) -> int | None:
    n = _num(v)
    return int(n) if n is not None else None


def _data(v: Any) -> datetime | None:
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None


def extrair_listings(dados: Any) -> list[dict[str, Any]]:
    """Tira a lista de anúncios da resposta. `ErroSchema` se o caminho não existe.

    Os destaques (`superPremium`) ficam de fora: não seguem a ordem por data.
    """
    try:
        itens = dados["search"]["result"]["listings"]
    except (KeyError, TypeError) as e:
        raise ErroSchema("zap: resposta sem search.result.listings") from e
    if not isinstance(itens, list):
        raise ErroSchema("zap: search.result.listings não é lista")
    return itens


class Zap(Site):
    name: ClassVar[str] = "zap"
    por_pagina: ClassVar[int] = 24  # a glue-api não devolve mais que 24

    def params(self, busca: BuscaConfig, pagina: int) -> dict[str, str]:
        """Só negócio, tipo, cidade, preço máximo e quartos vão na requisição.

        Banheiros e vagas ficam para o nosso filtro: se fossem aqui, o portal
        descartaria quem não informa o campo (plano/00).
        """
        f = busca.filtros
        cidade, estado = busca.cidade.nome, busca.cidade.estado
        # "2,3,4" = 2 ou mais quartos (o 4 do portal é "4+"). Conferido na Fase 0.
        quartos = ",".join(str(q) for q in range(max(f.quartos_min, 1), 5))
        return {
            "portal": "ZAP",
            "business": NEGOCIO[busca.negocio],
            "listingType": "USED",
            "unitTypes": TIPO[busca.tipo],
            "usageTypes": "RESIDENTIAL",
            "addressCity": cidade,
            "addressState": estado,
            "addressLocationId": f"BR>{sem_acento(estado)}>NULL>{sem_acento(cidade)}",
            "priceMax": str(f.preco_max),
            "bedrooms": quartos,
            "sort": "MOST_RECENT",
            "categoryPage": "RESULT",
            "size": str(self.por_pagina),
            "from": str(pagina * self.por_pagina),
        }

    def search(self, busca: BuscaConfig, pagina: int = 0) -> list[dict[str, Any]]:
        resp = self.sessao.get(URL_API, params=self.params(busca, pagina), headers=HEADERS)
        try:
            dados = resp.json()
        except ValueError as e:
            raise ErroSchema("zap: resposta não é JSON") from e
        return extrair_listings(dados)

    def normalize(self, raw: dict[str, Any]) -> Listing:
        item = raw.get("listing") or {}
        link = raw.get("link") or {}
        endereco = item.get("address") or {}
        ponto = endereco.get("point") or {}

        id_portal = _primeiro(item, "id", "listingId")
        if id_portal is None:
            raise ValueError("zap: anúncio sem id")  # a rodada conta como inválido
        href = _primeiro(link, "href", "url")
        url = (URL_SITE + href if str(href).startswith("/") else href) if href else None

        venda = _preco_venda(item.get("pricingInfos") or [])
        iptu_anual = _num(_primeiro(venda, "yearlyIptu", "iptu"))
        iptu_mensal = _num(venda.get("monthlyIptu"))
        if iptu_mensal is None and iptu_anual is not None:
            iptu_mensal = round(iptu_anual / 12, 2)  # a glue-api manda IPTU anual

        amenidades = item.get("amenities") or []
        bairro = _primeiro(endereco, "neighborhood", "neighbourhood")

        return Listing(
            id=f"zap:{id_portal}",
            portal="zap",
            url=url or "",
            titulo=_primeiro(item, "title") or _primeiro(link, "name"),
            bairro=bairro,
            bairro_norm=normalizar(bairro),
            lat=_num(_primeiro(ponto, "lat", "approximateLat")),
            lon=_num(_primeiro(ponto, "lon", "approximateLon")),
            preco=_num(_primeiro(venda, "price")),
            condominio=_num(_primeiro(venda, "monthlyCondoFee", "condoFee")),
            iptu=iptu_mensal,
            area_m2=_num(_primeiro(item, "usableAreas", "usableArea", "totalAreas")),
            quartos=_int(_primeiro(item, "bedrooms")),
            banheiros=_int(_primeiro(item, "bathrooms")),
            vagas=_int(_primeiro(item, "parkingSpaces")),
            elevador=True if "ELEVATOR" in amenidades else None,
            descricao=_primeiro(item, "description"),
            fotos=_fotos(raw.get("medias") or []),
            anunciante_tipo=ANUNCIANTE.get(item.get("contractType"), "desconhecido"),
            publicado_em=_data(_primeiro(item, "createdAt", "publishedAt")),
        )


def _preco_venda(precos: list[dict[str, Any]]) -> dict[str, Any]:
    for p in precos:
        if isinstance(p, dict) and p.get("businessType") == "SALE":
            return p
    return {}


def _fotos(medias: list[dict[str, Any]]) -> list[str]:
    fotos = []
    for m in medias:
        if not isinstance(m, dict) or m.get("type", "IMAGE") != "IMAGE" or not m.get("url"):
            continue
        url = m["url"]
        for marca, valor in FOTO.items():
            url = url.replace(marca, valor)
        fotos.append(url)
    return fotos
