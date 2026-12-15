from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
CONFIG_REAL = RAIZ / "config" / "busca.yaml"


@pytest.fixture
def busca():
    from imovelspy.config import carregar_busca

    return carregar_busca(CONFIG_REAL)


@pytest.fixture
def db_tmp(tmp_path):
    from imovelspy.store.db import init_db

    caminho, _ = init_db(tmp_path / "apto.db")
    return caminho
