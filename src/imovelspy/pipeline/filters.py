"""Filtro do anúncio contra `config/busca.yaml` (regras em plano/00).

- Preço, quartos, banheiros e vagas: abaixo do mínimo (ou acima do teto) reprova.
  Campo **ausente** passa, com a marca "dado faltando".
- Bairro:
  1. nome normalizado de um bairro principal (com sinônimos: Gentilândia = Benfica) passa;
  2. senão, com coordenada: passa se estiver a até `raio_arredores_km` do centroide
     de algum bairro principal;
  3. senão, sem coordenada: passa se o nome estiver em `arredores_por_nome`.
- Elevador é só informativo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from imovelspy.models import BuscaConfig, Listing
from imovelspy.pipeline.geo import Centroides, mais_proximo
from imovelspy.texto import normalizar

ViaBairro = Literal["principal", "raio", "arredor_nome"]


@dataclass
class Resultado:
    passou: bool
    reprovas: list[str] = field(default_factory=list)  # por que não passou
    faltando: list[str] = field(default_factory=list)  # obrigatório não informado
    bairro_alvo: str | None = None  # bairro principal que o anúncio "pertence"
    via: ViaBairro | None = None
    distancia_km: float | None = None  # só quando via == "raio"


class Filtro:
    """Prepara os nomes normalizados uma vez e avalia anúncios."""

    def __init__(self, busca: BuscaConfig, centroides: Centroides):
        self.busca = busca
        b = busca.bairros
        self.principais = {normalizar(n): n for n in b.principais}
        self.sinonimos = {normalizar(k): normalizar(v) for k, v in b.sinonimos.items()}
        self.arredores = {normalizar(n): n for n in b.arredores_por_nome}
        self.raio_km = b.raio_arredores_km
        # Só centroides de bairros principais contam para o raio.
        self.centroides = {
            n: c for n, c in centroides.items() if normalizar(n) in self.principais
        }

    def avaliar(self, item: Listing) -> Resultado:
        r = Resultado(passou=True)
        self._numericos(item, r)
        self._bairro(item, r)
        r.passou = not r.reprovas
        return r

    def _numericos(self, item: Listing, r: Resultado) -> None:
        f = self.busca.filtros
        if item.preco is None:
            r.faltando.append("preço")
        elif item.preco > f.preco_max:
            r.reprovas.append(f"preço {item.preco:,.0f} > {f.preco_max:,}")
        for campo, minimo in (
            ("quartos", f.quartos_min),
            ("banheiros", f.banheiros_min),
            ("vagas", f.vagas_min),
        ):
            valor = getattr(item, campo)
            if valor is None:
                r.faltando.append(campo)
            elif valor < minimo:
                r.reprovas.append(f"{campo} {valor} < {minimo}")
        if f.elevador_obrigatorio and item.elevador is False:
            r.reprovas.append("sem elevador")

    def _bairro(self, item: Listing, r: Resultado) -> None:
        nome = normalizar(item.bairro)
        nome = self.sinonimos.get(nome, nome) if nome else None
        if nome in self.principais:
            r.bairro_alvo, r.via = self.principais[nome], "principal"
            return
        if item.lat is not None and item.lon is not None:
            perto = mais_proximo(item.lat, item.lon, self.centroides)
            if perto and perto[1] <= self.raio_km:
                r.bairro_alvo, r.via, r.distancia_km = perto[0], "raio", round(perto[1], 2)
            else:
                dist = f"{perto[1]:.1f} km de {perto[0]}" if perto else "sem centroides"
                r.reprovas.append(f"bairro {item.bairro or '?'} fora do raio ({dist})")
            return
        if nome in self.arredores:
            r.via = "arredor_nome"
            return
        r.reprovas.append(f"bairro {item.bairro or 'não informado'} fora da região")
