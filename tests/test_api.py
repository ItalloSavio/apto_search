from fastapi.testclient import TestClient

from imovelspy.api import create_app
from tests.conftest import CONFIG_REAL


def test_health_sem_banco(tmp_path):
    cliente = TestClient(create_app(db=tmp_path / "nao_existe.db", config=CONFIG_REAL))
    r = cliente.get("/health")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["status"] == "ok"
    assert corpo["db_existe"] is False
    assert set(corpo["fontes"]) == {"zap", "olx"}


def test_health_com_banco(db_tmp):
    r = TestClient(create_app(db=db_tmp, config=CONFIG_REAL)).get("/health")
    corpo = r.json()
    assert corpo["db_existe"] is True
    assert corpo["fontes"]["zap"] == {
        "ultima_rodada": None, "suspenso_ate": None, "requisicoes_hoje": 0,
    }


def test_health_config_quebrada(tmp_path):
    ruim = tmp_path / "busca.yaml"
    ruim.write_text("negocio: aluguel\n", encoding="utf-8")
    r = TestClient(create_app(db=tmp_path / "x.db", config=ruim)).get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "erro"
