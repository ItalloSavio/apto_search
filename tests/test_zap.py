"""Coletor do ZAP sobre a fixture real da Fase 0 (offline)."""

import copy
import json
from datetime import UTC, datetime

import pytest

from imovelspy.sites.base import ErroSchema
from imovelspy.sites.zap import HEADERS, URL_API, Zap, extrair_listings
from tests.conftest import RAIZ

FIXTURE = RAIZ / "tests" / "fixtures" / "zap" / "busca_fortaleza.json"


@pytest.fixture(scope="module")
def resposta():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
def crus(resposta):
    return copy.deepcopy(extrair_listings(resposta))


@pytest.fixture
def zap():
    return Zap(sessao=None)


def test_fixture_tem_24_anuncios(crus):
    assert len(crus) == 24


def test_normalizacao_campo_a_campo(zap, crus):
    item = zap.normalize(crus[0])
    assert item.id == "zap:2927439935"
    assert item.portal == "zap"
    assert item.url == (
        "https://www.zapimoveis.com.br/imovel/"
        "venda-apartamento-2-quartos-com-piscina-messejana-fortaleza-ce-44m2-id-2927439935/"
    )
    assert item.titulo == "Apartamento com 2 Quartos à venda, 44m²"
    assert item.bairro == "Jangurussu"
    assert item.bairro_norm == "jangurussu"
    assert (item.lat, item.lon) == (-3.835329, -38.511279)
    assert item.preco == 25000
    assert item.condominio == 250
    assert item.iptu == 25  # 300/ano -> 25/mês
    assert item.area_m2 == 44
    assert (item.quartos, item.banheiros, item.vagas) == (2, 1, 1)
    assert item.elevador is None  # sem ELEVATOR nas amenidades = não informado
    assert item.descricao is None  # a busca não traz descrição
    assert item.anunciante_tipo == "imobiliaria"
    assert item.publicado_em == datetime(2026, 12, 15, 12, 9, 27, 993000, tzinfo=UTC)
    imagens = [m for m in crus[0]["medias"] if m["type"] == "IMAGE"]
    assert len(item.fotos) == len(imagens) == 26  # o vídeo fica de fora
    assert all("{" not in f for f in item.fotos)  # marcadores do modelo de URL preenchidos


def test_elevador_e_acento_no_bairro(zap, crus):
    benfica = next(r for r in crus if r["listing"]["id"] == "2927367234")
    item = zap.normalize(benfica)
    assert item.elevador is True
    assert item.bairro_norm == "benfica"
    genibau = zap.normalize(next(r for r in crus if r["listing"]["id"] == "2927367433"))
    assert genibau.bairro_norm == "genibau"


def test_todos_os_anuncios_da_fixture_normalizam(zap, crus):
    itens = [zap.normalize(r) for r in crus]
    assert all(i.preco and i.url and i.quartos and i.quartos >= 2 for i in itens)
    assert all(i.preco <= 500000 for i in itens)
    assert len({i.id for i in itens}) == 24


def test_nenhum_dado_de_anunciante_no_listing(zap, crus):
    dump = json.dumps([zap.normalize(r).model_dump(mode="json") for r in crus])
    for proibido in ("phones", "licenseNumber", "whatsapp", "accountLink", "advertiserId"):
        assert proibido not in dump


def test_campos_faltando_viram_none(zap, crus):
    raw = crus[0]
    item_ = raw["listing"]
    for campo in ("bathrooms", "parkingSpaces", "amenities", "createdAt", "usableAreas"):
        item_.pop(campo)
    item_["address"].pop("point")
    item_["pricingInfos"] = [{"businessType": "SALE", "price": 300000}]
    raw.pop("medias")
    item = zap.normalize(raw)
    assert item.preco == 300000
    assert item.banheiros is item.vagas is item.area_m2 is None
    assert item.condominio is item.iptu is item.lat is item.lon is None
    assert item.publicado_em is None and item.fotos == []


def test_variacao_de_formato(zap, crus):
    """Campos como escalar em vez de lista, número em texto, IPTU mensal."""
    raw = crus[0]
    raw["listing"]["bedrooms"] = 3
    raw["listing"]["usableAreas"] = "61"
    raw["listing"]["bathrooms"] = []
    raw["listing"]["pricingInfos"] = [
        {"businessType": "RENTAL", "price": 1500},
        {"businessType": "SALE", "price": "420000", "monthlyIptu": 40},
    ]
    item = zap.normalize(raw)
    assert (item.quartos, item.area_m2, item.banheiros) == (3, 61, None)
    assert (item.preco, item.iptu) == (420000, 40)


def test_contrato_de_particular(zap, crus):
    crus[0]["listing"]["contractType"] = "OWNER"
    assert zap.normalize(crus[0]).anunciante_tipo == "particular"
    crus[0]["listing"]["contractType"] = "ALGO_NOVO"
    assert zap.normalize(crus[0]).anunciante_tipo == "desconhecido"


def test_anuncio_sem_id_e_erro(zap, crus):
    crus[0]["listing"].pop("id")
    with pytest.raises(ValueError):
        zap.normalize(crus[0])


def test_resposta_vazia():
    assert extrair_listings({"search": {"result": {"listings": []}}}) == []


@pytest.mark.parametrize(
    "dados", [{}, {"search": {}}, {"search": {"result": {"listings": {}}}}, [], None]
)
def test_schema_quebrado(dados):
    with pytest.raises(ErroSchema):
        extrair_listings(dados)


def test_params_da_requisicao(zap, busca):
    p = zap.params(busca, pagina=2)
    assert p["business"] == "SALE" and p["unitTypes"] == "APARTMENT"
    assert p["priceMax"] == "500000" and p["bedrooms"] == "2,3,4"
    assert p["addressLocationId"] == "BR>Ceara>NULL>Fortaleza"
    assert p["sort"] == "MOST_RECENT"
    assert (p["size"], p["from"]) == ("24", "48")
    # banheiros e vagas nunca vão na requisição (plano/00)
    assert not any(k in p for k in ("bathrooms", "parkingSpaces"))


def test_search_usa_a_sessao(busca, resposta):
    chamadas = []

    class Resp:
        def json(self):
            return resposta

    class Sessao:
        def get(self, url, **kw):
            chamadas.append((url, kw))
            return Resp()

    assert len(Zap(Sessao()).search(busca, 0)) == 24
    url, kw = chamadas[0]
    assert url == URL_API and kw["headers"] == HEADERS and kw["params"]["from"] == "0"
