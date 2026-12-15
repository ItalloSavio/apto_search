import pytest
from pydantic import ValidationError

from imovelspy.models import Listing


def test_listing_minimo():
    item = Listing(id="zap:123", portal="zap", url="https://x")
    assert item.anunciante_tipo == "desconhecido"
    assert item.fotos == [] and item.ativo is True


@pytest.mark.parametrize("id_", ["123", "olx:123", "zap:"])
def test_listing_id_precisa_do_prefixo_do_portal(id_):
    with pytest.raises(ValidationError):
        Listing(id=id_, portal="zap", url="https://x")


def test_listing_nao_aceita_campo_de_anunciante():
    with pytest.raises(ValidationError):
        Listing(id="zap:1", portal="zap", url="u", telefone="85 99999-0000")
