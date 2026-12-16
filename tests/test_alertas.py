"""Fila de alertas, formatação da mensagem, envio e clique (Telegram falso)."""

from datetime import UTC, datetime, timedelta

import pytest

from imovelspy import alertas, envio
from imovelspy.models import Listing
from imovelspy.pipeline.filters import Filtro, Resultado
from imovelspy.pipeline.geo import carregar_centroides
from imovelspy.store import repo
from imovelspy.store.db import conectar
from imovelspy.telegram import Telegram
from tests.conftest import RAIZ

CENTROIDES = carregar_centroides(RAIZ / "config" / "bairros.yaml")
AGORA = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
CHAT = "4242"


def anuncio(n=1, **kw) -> Listing:
    base = dict(
        id=f"zap:{n}", portal="zap", url=f"https://www.zapimoveis.com.br/imovel/x-id-{n}/",
        titulo="Apto", preco=420000, area_m2=78, quartos=3, banheiros=2, vagas=2,
        condominio=450, iptu=90, bairro="Benfica", elevador=None,
        fotos=[f"https://img/{n}/{k}.jpg" for k in range(6)],
        publicado_em=AGORA - timedelta(days=3),
    )
    base.update(kw)
    return Listing(**base)


class TelegramFalso:
    """Registra as chamadas; `falhar` = {metodo: (codigo, descricao)}."""

    def __init__(self, falhar=None):
        self.chamadas = []
        self.falhar = falhar or {}
        self.proximo_id = 100

    def __call__(self, metodo, payload):
        self.chamadas.append((metodo, payload))
        if metodo in self.falhar:
            codigo, desc = self.falhar[metodo]
            return {"ok": False, "error_code": codigo, "description": desc}
        if metodo == "sendMessage":
            self.proximo_id += 1
            return {"ok": True, "result": {"message_id": self.proximo_id}}
        return {"ok": True, "result": True}

    def metodos(self):
        return [m for m, _ in self.chamadas]


@pytest.fixture
def conn(db_tmp):
    c = conectar(db_tmp)
    yield c
    c.close()


def tg(falso):
    return Telegram("TOKEN-SECRETO", CHAT, transporte=falso, dormir=lambda s: None)


# --- formatação -------------------------------------------------------------------


def test_mensagem_no_formato_do_plano(busca):
    item = anuncio()
    texto = alertas.formatar(item, Filtro(busca, CENTROIDES).avaliar(item), agora=AGORA)
    linhas = texto.splitlines()
    assert linhas[0] == "🏠 <b>Apto 3q · 78 m² · Benfica</b>"
    assert linhas[1] == "<b>R$ 420.000</b>  (R$ 5.385/m²)"
    assert linhas[2] == (
        "Condomínio R$ 450 · IPTU R$ 90/mês · 2 banheiros · 2 vagas · elevador não informado"
    )
    assert linhas[3] == "Portais: ZAP · no mercado há 3 dias"
    assert '<a href="https://www.zapimoveis.com.br/imovel/x-id-1/">Abrir no ZAP</a>' in texto
    assert "Nota" not in texto and "Riscos" not in texto  # Fases 5 e 6


def test_mensagem_com_dado_faltando_e_raio():
    item = anuncio(banheiros=None, condominio=None, iptu=None, bairro="Damas", area_m2=None)
    r = Resultado(passou=True, faltando=["banheiros"], bairro_alvo="Rodolfo Teófilo",
                  via="raio", distancia_km=0.47)
    texto = alertas.formatar(item, r, agora=AGORA)
    assert texto.splitlines()[0] == "🏠 <b>Apto 3q · Damas</b>"
    assert "Condomínio" not in texto and "IPTU" not in texto
    assert "📍 Damas, a 0,5 km do centro de Rodolfo Teófilo" in texto
    assert "⚠️ Dado faltando: banheiros" in texto


def test_mensagem_escapa_html():
    item = anuncio(bairro="A & <B>")
    texto = alertas.formatar(item, Resultado(passou=True), agora=AGORA)
    assert "A &amp; &lt;B&gt;" in texto and "<B>" not in texto


def test_status_na_mensagem_e_no_teclado():
    texto = alertas.formatar(anuncio(), Resultado(passou=True), "interessa", agora=AGORA)
    assert texto.endswith("<b>Status:</b> ⭐ Interessa")
    botoes = alertas.teclado(7, "interessa")["inline_keyboard"][0]
    assert [b["text"] for b in botoes] == ["✅ Interessa", "👎 Descartar"]
    assert [b["callback_data"] for b in botoes] == ["fb:7:interessa", "fb:7:descartado"]


def test_publicado_hoje_e_fotos_no_maximo_4():
    assert "publicado hoje" in alertas.formatar(
        anuncio(publicado_em=AGORA), Resultado(passou=True), agora=AGORA
    )
    assert len(alertas.fotos(anuncio())) == 4


@pytest.mark.parametrize("dado,esperado", [
    ("fb:12:interessa", (12, "interessa")), ("fb:3:descartado", (3, "descartado")),
    ("fb:x:interessa", None), ("fb:1:vendido", None), ("outra:1:interessa", None), ("", None),
])
def test_interpretar_callback(dado, esperado):
    assert alertas.interpretar_callback(dado) == esperado


# --- fila ---------------------------------------------------------------------------


def test_enfileira_so_quem_passa_e_nunca_duas_vezes(conn, busca):
    bom, ruim = anuncio(1), anuncio(2, bairro="Messejana")
    novos = repo.upsert_listings(conn, [bom, ruim], AGORA)
    r = alertas.enfileirar_novos(conn, busca, CENTROIDES, novos)
    assert (r.avaliados, r.passaram, r.enfileirados) == (2, 1, 1)
    again = alertas.enfileirar_novos(conn, busca, CENTROIDES, novos)
    assert again.enfileirados == 0
    assert alertas.backfill(conn, busca, CENTROIDES).enfileirados == 0
    assert conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 1


def test_backfill_pega_ativos_nunca_alertados(conn, busca):
    repo.upsert_listings(conn, [anuncio(1), anuncio(2), anuncio(3, bairro="Messejana")], AGORA)
    conn.execute("UPDATE listings SET ativo=0 WHERE id='zap:2'")
    conn.commit()
    r = alertas.backfill(conn, busca, CENTROIDES)
    assert (r.passaram, r.enfileirados) == (1, 1)


# --- envio ------------------------------------------------------------------------


def _com_alertas(conn, busca, n=2):
    repo.upsert_listings(conn, [anuncio(i) for i in range(1, n + 1)], AGORA)
    alertas.backfill(conn, busca, CENTROIDES)


def test_envia_fotos_e_texto_e_marca_enviado(conn, busca):
    _com_alertas(conn, busca)
    falso = TelegramFalso()
    res = envio.enviar_pendentes(conn, busca, CENTROIDES, tg(falso), dormir=lambda s: None)
    assert (res.enviados, res.restantes, res.erros) == (2, 0, [])
    assert falso.metodos() == ["sendMediaGroup", "sendMessage"] * 2
    album = falso.chamadas[0][1]
    assert len(album["media"]) == 4 and album["chat_id"] == CHAT
    msg = falso.chamadas[1][1]
    assert msg["parse_mode"] == "HTML" and msg["reply_markup"]["inline_keyboard"]
    linha = conn.execute("SELECT * FROM alerts ORDER BY id").fetchone()
    assert linha["telegram_message_id"] == 101 and linha["enviado_em"]
    assert repo.status_atual(conn, linha["cluster_id"]) == "novo"
    # Chamar de novo não reenvia nada.
    res2 = envio.enviar_pendentes(conn, busca, CENTROIDES, tg(falso), dormir=lambda s: None)
    assert res2.enviados == 0 and len(falso.chamadas) == 4


def test_uma_foto_usa_sendphoto_e_sem_foto_so_texto(conn, busca):
    repo.upsert_listings(conn, [anuncio(1, fotos=["https://f/1.jpg"]), anuncio(2, fotos=[])], AGORA)
    alertas.backfill(conn, busca, CENTROIDES)
    falso = TelegramFalso()
    envio.enviar_pendentes(conn, busca, CENTROIDES, tg(falso), dormir=lambda s: None)
    assert falso.metodos() == ["sendPhoto", "sendMessage", "sendMessage"]


def test_foto_que_falha_nao_impede_o_alerta(conn, busca):
    _com_alertas(conn, busca, 1)
    falso = TelegramFalso(falhar={"sendMediaGroup": (400, "wrong file identifier")})
    res = envio.enviar_pendentes(conn, busca, CENTROIDES, tg(falso), dormir=lambda s: None)
    assert res.enviados == 1


def test_texto_que_falha_fica_pendente_e_token_errado_para_tudo(conn, busca):
    _com_alertas(conn, busca, 3)
    falso = TelegramFalso(falhar={"sendMessage": (401, "Unauthorized")})
    res = envio.enviar_pendentes(conn, busca, CENTROIDES, tg(falso), dormir=lambda s: None)
    assert res.enviados == 0 and res.restantes == 3
    assert falso.metodos().count("sendMessage") == 1  # parou no primeiro 401
    erro = conn.execute("SELECT erro FROM alerts ORDER BY id").fetchone()[0]
    assert "401" in erro and "TOKEN-SECRETO" not in erro


def test_429_do_telegram_espera_e_tenta_de_novo():
    respostas = [
        {"ok": False, "error_code": 429, "description": "Too Many",
         "parameters": {"retry_after": 3}},
        {"ok": True, "result": {"message_id": 1}},
    ]
    esperas = []
    cliente = Telegram("T", CHAT, transporte=lambda m, p: respostas.pop(0), dormir=esperas.append)
    assert cliente.enviar_texto("oi")["message_id"] == 1
    assert esperas == [3.0]


# --- clique -------------------------------------------------------------------------


def _update(cluster, acao, chat=CHAT, message_id=101):
    return {
        "update_id": 1,
        "callback_query": {
            "id": "cb1", "data": f"fb:{cluster}:{acao}",
            "message": {"message_id": message_id, "chat": {"id": int(chat)}},
        },
    }


def _enviado(conn, busca):
    _com_alertas(conn, busca, 1)
    envio.enviar_pendentes(conn, busca, CENTROIDES, tg(TelegramFalso()), dormir=lambda s: None)
    return conn.execute("SELECT cluster_id FROM alerts").fetchone()[0]


def test_clique_grava_evento_e_edita_mensagem(conn, busca):
    cluster = _enviado(conn, busca)
    falso = TelegramFalso()
    r = envio.processar_clique(conn, busca, CENTROIDES, tg(falso), _update(cluster, "interessa"))
    assert r == {"ok": True, "cluster_id": cluster, "status": "interessa", "evento": True}
    assert falso.metodos() == ["editMessageText", "answerCallbackQuery"]
    edit = falso.chamadas[0][1]
    assert edit["message_id"] == 101 and "Status:</b> ⭐ Interessa" in edit["text"]
    assert edit["reply_markup"]["inline_keyboard"][0][0]["text"] == "✅ Interessa"
    ev = conn.execute("SELECT de, para FROM feedback_events").fetchall()
    assert [tuple(e) for e in ev] == [("novo", "interessa")]

    # Troca para descartado e clique repetido
    envio.processar_clique(conn, busca, CENTROIDES, tg(falso), _update(cluster, "descartado"))
    r3 = envio.processar_clique(conn, busca, CENTROIDES, tg(falso), _update(cluster, "descartado"))
    assert r3["evento"] is False
    ev = conn.execute("SELECT de, para FROM feedback_events ORDER BY id").fetchall()
    assert [tuple(e) for e in ev] == [("novo", "interessa"), ("interessa", "descartado")]
    assert repo.status_atual(conn, cluster) == "descartado"


def test_clique_de_outro_chat_e_ignorado(conn, busca):
    cluster = _enviado(conn, busca)
    falso = TelegramFalso()
    r = envio.processar_clique(
        conn, busca, CENTROIDES, tg(falso), _update(cluster, "interessa", chat="999")
    )
    assert r["ok"] is False and falso.chamadas == []
    assert conn.execute("SELECT COUNT(*) FROM feedback_events").fetchone()[0] == 0


def test_update_sem_callback_e_ignorado(conn, busca):
    r = envio.processar_clique(conn, busca, CENTROIDES, tg(TelegramFalso()), {"message": {}})
    assert r["ignorado"] == "sem callback_query"
