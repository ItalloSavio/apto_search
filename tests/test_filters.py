"""Filtro de anúncios e geografia (casos de borda de bairro, raio, campo ausente)."""

import pytest

from imovelspy.models import Listing
from imovelspy.pipeline.filters import Filtro
from imovelspy.pipeline.geo import carregar_centroides, haversine_km, mais_proximo
from tests.conftest import RAIZ

CENTROIDES = carregar_centroides(RAIZ / "config" / "bairros.yaml")
BENFICA = CENTROIDES["Benfica"]


def anuncio(**kw) -> Listing:
    base = dict(
        id="zap:1", portal="zap", url="https://x", preco=400000, quartos=3, banheiros=2,
        vagas=1, bairro="Benfica",
    )
    base.update(kw)
    return Listing(**base)


@pytest.fixture
def filtro(busca):
    return Filtro(busca, CENTROIDES)


def test_haversine_conhecido():
    # 1 grau de latitude ~ 111,2 km
    assert haversine_km(0, 0, 1, 0) == pytest.approx(111.19, rel=1e-3)
    assert haversine_km(*BENFICA, *BENFICA) == 0


def test_centroides_dos_10_bairros_em_fortaleza(busca):
    assert set(CENTROIDES) == set(busca.bairros.principais)
    for lat, lon in CENTROIDES.values():
        assert -3.9 < lat < -3.6 and -38.7 < lon < -38.4


def test_mais_proximo():
    nome, km = mais_proximo(BENFICA[0] + 0.001, BENFICA[1], CENTROIDES)
    assert nome == "Benfica" and km < 0.2


def test_passa_no_bairro_principal(filtro):
    r = filtro.avaliar(anuncio())
    assert r.passou and r.via == "principal" and r.bairro_alvo == "Benfica"


@pytest.mark.parametrize("nome", ["BENFICA", "benfica", " Benfica ", "Rodolfo Teofilo",
                                  "rodolfo-teófilo", "FÁTIMA", "Jose Bonifacio"])
def test_nome_normalizado(filtro, nome):
    assert filtro.avaliar(anuncio(bairro=nome)).passou


def test_gentilandia_conta_como_benfica(filtro):
    r = filtro.avaliar(anuncio(bairro="Gentilândia"))
    assert r.passou and r.bairro_alvo == "Benfica"


def test_principal_passa_mesmo_com_coordenada_longe(filtro):
    """O nome do bairro principal vale por si; coordenada do portal pode estar errada."""
    assert filtro.avaliar(anuncio(bairro="Benfica", lat=-3.80, lon=-38.45)).passou


def test_raio_com_coordenada(filtro):
    # ~1 km ao sul do centro de Benfica, num bairro que não é principal
    r = filtro.avaliar(anuncio(bairro="Bairro Qualquer", lat=BENFICA[0] - 0.009, lon=BENFICA[1]))
    assert r.passou and r.via == "raio" and r.bairro_alvo == "Benfica"
    assert r.distancia_km == pytest.approx(1.0, abs=0.05)


def test_fora_do_raio_reprova_mesmo_sendo_arredor_por_nome(filtro):
    """Com coordenada vale o raio: o nome do arredor não salva (plano/00)."""
    longe = (-3.80, -38.45)
    r = filtro.avaliar(anuncio(bairro="Damas", lat=longe[0], lon=longe[1]))
    assert not r.passou and "fora do raio" in r.reprovas[0]


def test_limite_do_raio(filtro, busca):
    raio = busca.bairros.raio_arredores_km
    # Ponto ao norte de Farias Brito, longe dos outros centroides
    fb = CENTROIDES["Farias Brito"]
    grau_km = 111.19
    dentro = anuncio(bairro="X", lat=fb[0] + (raio - 0.05) / grau_km, lon=fb[1])
    fora = anuncio(bairro="X", lat=fb[0] + (raio + 0.05) / grau_km, lon=fb[1])
    assert filtro.avaliar(dentro).passou
    assert not filtro.avaliar(fora).passou


def test_sem_coordenada_vale_lista_de_arredores(filtro):
    r = filtro.avaliar(anuncio(bairro="Dionísio Torres"))
    assert r.passou and r.via == "arredor_nome"
    assert not filtro.avaliar(anuncio(bairro="Messejana")).passou


def test_sem_bairro_e_sem_coordenada_reprova(filtro):
    assert not filtro.avaliar(anuncio(bairro=None)).passou


@pytest.mark.parametrize("campo,valor", [
    ("preco", 500001), ("quartos", 1), ("banheiros", 1), ("vagas", 0),
])
def test_numerico_abaixo_do_minimo_reprova(filtro, campo, valor):
    r = filtro.avaliar(anuncio(**{campo: valor}))
    assert not r.passou and r.reprovas


def test_limites_exatos_passam(filtro):
    assert filtro.avaliar(anuncio(preco=500000, quartos=2, banheiros=2, vagas=1)).passou


@pytest.mark.parametrize("campo", ["quartos", "banheiros", "vagas"])
def test_campo_ausente_passa_com_marca(filtro, campo):
    r = filtro.avaliar(anuncio(**{campo: None}))
    assert r.passou and r.faltando == [campo]


def test_elevador_e_so_informativo(filtro):
    assert filtro.avaliar(anuncio(elevador=False)).passou
    assert filtro.avaliar(anuncio(elevador=None)).passou
