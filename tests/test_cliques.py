"""Ouvinte de cliques por long polling (Telegram falso)."""

import time

from imovelspy import alertas, envio
from imovelspy.cliques import OuvinteCliques
from imovelspy.store import repo
from imovelspy.store.db import conectar
from imovelspy.telegram import Telegram
from tests.conftest import CONFIG_REAL, RAIZ
from tests.test_alertas import AGORA, CENTROIDES, CHAT, TelegramFalso, anuncio

BAIRROS = RAIZ / "config" / "bairros.yaml"


class TelegramComFila(TelegramFalso):
    """getUpdates devolve os lotes de `fila`, um por chamada, e registra o offset."""

    def __init__(self, fila, **kw):
        super().__init__(**kw)
        self.fila = list(fila)
        self.offsets = []

    def __call__(self, metodo, payload):
        if metodo == "getUpdates":
            self.chamadas.append((metodo, payload))
            self.offsets.append(payload.get("offset"))
            if self.fila and isinstance(self.fila[0], dict) and "erro" in self.fila[0]:
                codigo = self.fila.pop(0)["erro"]
                return {"ok": False, "error_code": codigo, "description": "x"}
            return {"ok": True, "result": self.fila.pop(0) if self.fila else []}
        return super().__call__(metodo, payload)


def clique(update_id, cluster, acao, chat=CHAT):
    return {"update_id": update_id, "callback_query": {
        "id": f"cb{update_id}", "data": f"fb:{cluster}:{acao}",
        "message": {"message_id": 101, "chat": {"id": int(chat)}}}}


def preparar(db, busca):
    conn = conectar(db)
    repo.upsert_listings(conn, [anuncio(1)], AGORA)
    alertas.backfill(conn, busca, CENTROIDES)
    envio.enviar_pendentes(conn, busca, CENTROIDES,
                           Telegram("T", CHAT, transporte=TelegramFalso()), dormir=lambda s: None)
    cluster = conn.execute("SELECT cluster_id FROM alerts").fetchone()[0]
    conn.close()
    return cluster


def ouvinte(db, falso):
    tg = Telegram("T", CHAT, transporte=falso, dormir=lambda s: None)
    return OuvinteCliques(db, CONFIG_REAL, BAIRROS, lambda: tg, espera_s=0), tg


def test_rodada_processa_cliques_e_avanca_offset(db_tmp, busca):
    cluster = preparar(db_tmp, busca)
    falso = TelegramComFila([
        [clique(10, cluster, "interessa"), {"update_id": 11, "message": {"text": "oi"}}],
        [clique(12, cluster, "descartado")],
    ])
    o, tg = ouvinte(db_tmp, falso)
    assert o.rodada(tg) == 1
    assert o.offset == 12  # confirma o 10 e o 11 (mensagem comum é pulada)
    assert o.rodada(tg) == 1
    assert falso.offsets == [None, 12]
    conn = conectar(db_tmp)
    ev = [tuple(r) for r in conn.execute("SELECT de, para FROM feedback_events ORDER BY id")]
    assert ev == [("novo", "interessa"), ("interessa", "descartado")]
    assert "editMessageText" in falso.metodos()
    pedido = falso.chamadas[0][1]
    assert pedido["allowed_updates"] == ["callback_query"]


def test_clique_com_erro_nao_trava_a_fila(db_tmp, busca):
    cluster = preparar(db_tmp, busca)
    falso = TelegramComFila([[clique(20, 999, "interessa"), clique(21, cluster, "interessa")]])
    o, tg = ouvinte(db_tmp, falso)
    o.rodada(tg)
    assert o.offset == 22
    assert conectar(db_tmp).execute("SELECT COUNT(*) FROM feedback_events").fetchone()[0] == 1


def test_laco_em_thread_sobrevive_a_erro_e_para(db_tmp, busca, monkeypatch):
    import imovelspy.cliques as mod

    monkeypatch.setattr(mod, "PAUSA_ERRO_S", (0.01,))
    cluster = preparar(db_tmp, busca)
    falso = TelegramComFila([{"erro": 502}, [clique(30, cluster, "interessa")]])
    o, _ = ouvinte(db_tmp, falso)
    o.iniciar()
    for _ in range(200):
        if o.processados:
            break
        time.sleep(0.01)
    o.parar()
    assert o.processados == 1 and not o.vivo


def test_token_recusado_desliga_o_ouvinte(db_tmp):
    falso = TelegramComFila([{"erro": 401}])
    o, _ = ouvinte(db_tmp, falso)
    o.iniciar()
    o._thread.join(2)
    assert not o.vivo


def test_app_com_ouvinte_liga_e_mostra_no_health(db_tmp):
    from fastapi.testclient import TestClient

    from imovelspy.api import create_app

    falso = TelegramComFila([])
    tg = Telegram("T", CHAT, transporte=falso, dormir=lambda s: None)
    app = create_app(db=db_tmp, config=CONFIG_REAL, centroides=BAIRROS,
                     telegram=lambda: tg, ouvir_cliques=True)
    with TestClient(app) as cliente:  # o "with" roda o ciclo de vida (liga e desliga)
        estado = cliente.get("/health").json()["ouvinte_cliques"]
        assert estado["ligado"] is True
    assert "getUpdates" in falso.metodos()


def test_app_sem_telegram_no_env_sobe_sem_ouvinte(db_tmp, monkeypatch):
    from fastapi.testclient import TestClient

    from imovelspy.api import create_app

    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    app = create_app(db=db_tmp, config=CONFIG_REAL, centroides=BAIRROS, ouvir_cliques=True)
    with TestClient(app) as cliente:
        assert cliente.get("/health").json()["ouvinte_cliques"] == {"ligado": False}
