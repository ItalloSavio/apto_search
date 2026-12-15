import pytest
import yaml

from imovelspy.config import ConfigInvalida, carregar_busca, carregar_env
from tests.conftest import CONFIG_REAL


def test_config_real_bate_com_o_plano(busca):
    f = busca.filtros
    assert (f.preco_max, f.quartos_min, f.banheiros_min, f.vagas_min) == (500000, 2, 2, 1)
    assert f.elevador_obrigatorio is False
    assert len(busca.bairros.principais) == 10
    assert "Benfica" in busca.bairros.principais
    assert busca.bairros.sinonimos == {"Gentilândia": "Benfica"}
    assert len(busca.bairros.arredores_por_nome) == 12
    assert busca.bairros.raio_arredores_km == 1.5


def test_limites_de_coleta_do_claude_md(busca):
    c = busca.coleta
    assert c.portais == ["zap", "olx"]
    assert c.rodadas_por_dia_max == 4
    assert c.paginas_por_rodada_max == 5
    assert c.paginas_carga_inicial_max == 10
    assert c.pausa_entre_paginas_s == (3, 8)
    assert c.pausa_entre_portais_s == (10, 20)
    assert c.requisicoes_por_dia_max == 25
    assert c.suspensao_bloqueio_h == 24


def _com(tmp_path, alterar):
    dados = yaml.safe_load(CONFIG_REAL.read_text(encoding="utf-8"))
    alterar(dados)
    p = tmp_path / "busca.yaml"
    p.write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")
    return p


@pytest.mark.parametrize(
    "alterar",
    [
        lambda d: d["filtros"].pop("preco_max"),
        lambda d: d["filtros"].update(preco_max=-1),
        lambda d: d["filtros"].update(campo_inventado=1),
        lambda d: d["coleta"].update(pausa_entre_paginas_s=[8, 3]),
        lambda d: d["coleta"].update(rodadas_por_dia_max=10),
        lambda d: d["coleta"].update(portais=["zap", "zap"]),
        lambda d: d.update(negocio="aluguel"),
    ],
    ids=["sem-preco", "preco-negativo", "campo-extra", "pausa-invertida",
         "rodadas-demais", "portal-repetido", "aluguel"],
)
def test_config_invalida_falha(tmp_path, alterar):
    with pytest.raises(ConfigInvalida):
        carregar_busca(_com(tmp_path, alterar))


def test_config_inexistente(tmp_path):
    with pytest.raises(ConfigInvalida, match="não encontrada"):
        carregar_busca(tmp_path / "nada.yaml")


def test_config_por_variavel_de_ambiente(tmp_path, monkeypatch):
    p = _com(tmp_path, lambda d: d["filtros"].update(preco_max=400000))
    monkeypatch.setenv("IMOVELSPY_CONFIG", str(p))
    assert carregar_busca().filtros.preco_max == 400000


def test_carregar_env_nao_sobrescreve(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# comentário\nIMOVELSPY_X=do_arquivo\nIMOVELSPY_Y='aspas'\n", encoding="utf-8")
    monkeypatch.setenv("IMOVELSPY_X", "ja_definido")
    monkeypatch.delenv("IMOVELSPY_Y", raising=False)
    carregar_env(env)
    import os

    assert os.environ["IMOVELSPY_X"] == "ja_definido"
    assert os.environ["IMOVELSPY_Y"] == "aspas"
    monkeypatch.delenv("IMOVELSPY_Y")
