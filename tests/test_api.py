import copy

import pytest
from fastapi.testclient import TestClient

from imovelspy.api import create_app
from imovelspy.telegram import Telegram
from tests.conftest import CONFIG_REAL
from tests.test_alertas import TelegramFalso
from tests.test_coleta import Rede, anuncio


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


# --- Fase 3: /runs, /alerts, /feedback ------------------------------------------

CENTROIDES = CONFIG_REAL.parent / "bairros.yaml"


def anuncio_em(n, bairro, preco=400000):
    raw = copy.deepcopy(anuncio(n))
    raw["listing"]["address"]["neighborhood"] = bairro
    raw["listing"]["address"].pop("point", None)
    raw["listing"]["bathrooms"] = [2]
    raw["listing"]["pricingInfos"][0]["price"] = preco
    return raw


@pytest.fixture
def mundo(db_tmp):
    falso = TelegramFalso()
    estado = {"rede": None}

    def app(**kw):
        return TestClient(create_app(
            db=db_tmp, config=CONFIG_REAL, centroides=CENTROIDES,
            telegram=lambda: Telegram("T", "4242", transporte=falso, dormir=lambda s: None),
            sessao_http=estado["rede"], dormir=lambda s: None, **kw,
        ))

    return app, falso, estado


def test_runs_enfileira_e_send_envia(mundo):
    app, falso, estado = mundo
    estado["rede"] = Rede([anuncio_em(0, "Benfica"), anuncio_em(1, "Messejana"),
                           anuncio_em(2, "Gentilândia")])
    cliente = app()
    r = cliente.post("/runs").json()
    assert r["portais"]["zap"]["novos"] == 3
    assert r["portais"]["zap"]["enfileirados"] == 2
    assert r["avisos"] == []
    pend = cliente.get("/alerts/pending").json()
    assert len(pend) == 2 and pend[0]["texto"].startswith("🏠")
    enviados = cliente.post("/alerts/send", json={}).json()
    assert enviados == {"enviados": 2, "erros": [], "restantes": 0}
    assert cliente.get("/alerts/pending").json() == []


def test_runs_com_bloqueio_avisa_no_telegram(mundo):
    app, falso, estado = mundo
    estado["rede"] = Rede([anuncio_em(0, "Benfica")], bloquear_na=0)
    r = app().post("/runs").json()
    assert r["portais"]["zap"]["erro"] == "bloqueio 403"
    assert r["avisos_enviados"] == 1
    metodo, payload = falso.chamadas[0]
    assert metodo == "sendMessage" and "ZAP bloqueou" in payload["text"]


def test_feedback_por_update_do_telegram(mundo):
    app, falso, estado = mundo
    estado["rede"] = Rede([anuncio_em(0, "Benfica")])
    cliente = app()
    cliente.post("/runs")
    cliente.post("/alerts/send", json={})
    cluster = 1  # banco novo: o primeiro cluster criado
    update = {"update_id": 9, "callback_query": {
        "id": "c", "data": f"fb:{cluster}:interessa",
        "message": {"message_id": 101, "chat": {"id": 4242}}}}
    r = cliente.post("/feedback", json=update).json()
    assert r["status"] == "interessa" and r["evento"] is True
    assert "editMessageText" in falso.metodos()


def test_feedback_direto_valida_acao(mundo):
    app, _, estado = mundo
    estado["rede"] = Rede([anuncio_em(0, "Benfica")])
    cliente = app()
    cliente.post("/runs")
    fb = lambda corpo: cliente.post("/feedback", json=corpo).status_code  # noqa: E731
    assert fb({"cluster_id": 1, "acao": "vendido"}) == 422
    assert fb({"cluster_id": 99, "acao": "interessa"}) == 404
    ok = cliente.post("/feedback", json={"cluster_id": 1, "acao": "descartado"}).json()
    assert ok["evento"] is True


def test_token_obrigatorio_quando_configurado(mundo, monkeypatch):
    app, _, estado = mundo
    estado["rede"] = Rede([])
    monkeypatch.setenv("IMOVELSPY_API_TOKEN", "segredo")
    cliente = app()
    assert cliente.get("/health").status_code == 200  # health é livre
    def com(token):
        headers = {"X-Imovelspy-Token": token} if token else {}
        return cliente.get("/alerts/pending", headers=headers).status_code

    assert (com(None), com("errado"), com("segredo")) == (401, 401, 200)


def test_send_sem_telegram_configurado_da_503(db_tmp, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    cliente = TestClient(create_app(db=db_tmp, config=CONFIG_REAL, centroides=CENTROIDES))
    assert cliente.post("/alerts/send", json={}).status_code == 503
