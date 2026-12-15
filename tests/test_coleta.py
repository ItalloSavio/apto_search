"""Regras da rodada (paginação, teto, freio, source_runs) com rede falsa.

A rede falsa devolve páginas montadas a partir da fixture real: cada página tem
24 anúncios com ids e datas sintéticos, em ordem decrescente de publicação.
"""

import copy
import json
from datetime import UTC, datetime, timedelta

import pytest

from imovelspy.coleta import coletar_portal
from imovelspy.sites.zap import Zap
from imovelspy.store import repo
from imovelspy.store.db import conectar
from tests.conftest import RAIZ

BASE = json.loads(
    (RAIZ / "tests/fixtures/zap/busca_fortaleza.json").read_text(encoding="utf-8")
)["search"]["result"]["listings"][0]
AGORA = datetime(2026, 12, 15, 15, 0, tzinfo=UTC)


def anuncio(n: int) -> dict:
    """Anúncio n: quanto maior n, mais antigo (1 hora por anúncio)."""
    raw = copy.deepcopy(BASE)
    raw["listing"]["id"] = str(1000 + n)
    raw["listing"]["createdAt"] = (AGORA - timedelta(hours=n)).isoformat()
    return raw


class Resp:
    def __init__(self, status=200, dados=None):
        self.status_code = status
        self._dados = dados
        self.text = json.dumps(dados) if dados is not None else "bloqueado"

    def json(self):
        return self._dados

    def raise_for_status(self):
        pass


class Rede:
    """Simula a glue-api: `inventario` em ordem, paginado por `from`/`size`."""

    def __init__(self, inventario, bloquear_na=None, status_bloqueio=403):
        self.inventario = inventario
        self.bloquear_na = bloquear_na
        self.status_bloqueio = status_bloqueio
        self.paginas_pedidas = []

    def get(self, url, params=None, **kw):
        inicio, tamanho = int(params["from"]), int(params["size"])
        pagina = inicio // tamanho
        self.paginas_pedidas.append(pagina)
        if pagina == self.bloquear_na:
            return Resp(self.status_bloqueio)
        itens = self.inventario[inicio : inicio + tamanho]
        return Resp(200, {"search": {"result": {"listings": itens}}})


@pytest.fixture
def conn(db_tmp):
    c = conectar(db_tmp)
    yield c
    c.close()


def rodar(conn, busca, rede, quando=AGORA, **kw):
    return coletar_portal(
        conn, Zap, busca, sessao_http=rede, dormir=lambda s: None, agora=lambda: quando, **kw
    )


def runs(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM source_runs ORDER BY id")]


def test_carga_inicial_vai_ate_10_paginas(conn, busca):
    rede = Rede([anuncio(n) for n in range(24 * 12)])
    rodada = rodar(conn, busca, rede)
    assert rede.paginas_pedidas == list(range(10))
    assert rodada.run.carga_inicial and rodada.motivo_parada == "teto_de_paginas"
    assert rodada.run.itens == rodada.run.novos == 240
    r = runs(conn)[0]
    assert (r["itens"], r["novos"], r["requisicoes"], r["carga_inicial"], r["erro"]) == (
        240, 240, 10, 1, None,
    )


def test_rodada_normal_para_no_primeiro_conhecido(conn, busca):
    rodar(conn, busca, Rede([anuncio(n) for n in range(24)]))  # carga inicial: 0..23
    # 30 anúncios novos publicados depois: página 0 toda nova, página 1 tem conhecidos.
    novos = [anuncio(-n) for n in range(30, 0, -1)]
    rede = Rede(novos + [anuncio(n) for n in range(24 * 6)])
    rodada = rodar(conn, busca, rede, quando=AGORA + timedelta(hours=40))
    assert rede.paginas_pedidas == [0, 1]
    assert rodada.motivo_parada == "achou_conhecido"
    assert not rodada.run.carga_inicial
    assert rodada.run.novos == 30


def test_rodada_normal_respeita_teto_de_5_paginas(conn, busca):
    rodar(conn, busca, Rede([anuncio(n) for n in range(10)]))  # carga pequena
    novos = [anuncio(-n) for n in range(24 * 8, 0, -1)]
    rede = Rede(novos + [anuncio(n) for n in range(10)])
    rodada = rodar(conn, busca, rede, quando=AGORA + timedelta(days=9))
    assert rede.paginas_pedidas == [0, 1, 2, 3, 4]
    assert rodada.motivo_parada == "teto_de_paginas"
    assert rodada.run.novos == 120


def test_pagina_curta_nao_encerra_so_pagina_vazia(conn, busca):
    rede = Rede([anuncio(n) for n in range(30)])
    rodada = rodar(conn, busca, rede)
    assert rede.paginas_pedidas == [0, 1, 2]  # página 1 tem 6, a 2 vem vazia
    assert rodada.motivo_parada == "fim_da_busca" and rodada.run.itens == 30


@pytest.mark.parametrize("status", [403, 429])
def test_freio_de_emergencia_suspende_por_24h(conn, busca, status):
    rede = Rede([anuncio(n) for n in range(24 * 5)], bloquear_na=2, status_bloqueio=status)
    rodada = rodar(conn, busca, rede)
    assert rede.paginas_pedidas == [0, 1, 2]  # nenhuma nova tentativa depois do bloqueio
    assert rodada.run.bloqueio == str(status)
    assert rodada.run.itens == 48  # o que veio antes do bloqueio é guardado
    assert rodada.suspenso_ate == AGORA + timedelta(hours=24)
    assert runs(conn)[0]["bloqueio"] == str(status)

    # Próxima rodada, 6 h depois: nem chega a fazer requisição.
    rede2 = Rede([anuncio(n) for n in range(24)])
    pulada = rodar(conn, busca, rede2, quando=AGORA + timedelta(hours=6))
    assert rede2.paginas_pedidas == [] and pulada.motivo_parada == "suspenso"
    assert len(runs(conn)) == 1

    # Passadas 24 h, volta.
    rede3 = Rede([anuncio(n) for n in range(24)])
    rodar(conn, busca, rede3, quando=AGORA + timedelta(hours=25))
    assert rede3.paginas_pedidas == [0]


def test_teto_diario(conn, busca):
    rodar(conn, busca, Rede([anuncio(n) for n in range(5)]))  # carga (não conta no teto)
    teto = busca.coleta.requisicoes_por_dia_max
    repo.salvar_source_run(
        conn, repo.SourceRun(portal="zap", inicio=AGORA, requisicoes=teto - 2)
    )
    novos = [anuncio(-n) for n in range(24 * 5, 0, -1)]
    rede = Rede(novos + [anuncio(n) for n in range(5)])
    rodada = rodar(conn, busca, rede, quando=AGORA + timedelta(minutes=1))
    assert rede.paginas_pedidas == [0, 1]
    assert rodada.run.erro == "teto_diario" and rodada.run.itens == 48


def test_schema_quebrado_registra_erro(conn, busca):
    class RedeQuebrada(Rede):
        def get(self, url, params=None, **kw):
            self.paginas_pedidas.append(0)
            return Resp(200, {"resultado": []})

    rodada = rodar(conn, busca, RedeQuebrada([]))
    assert rodada.run.erro == "schema"
    assert runs(conn)[0]["erro"] == "schema"


def test_mais_da_metade_invalida_e_erro_de_schema(conn, busca):
    itens = [anuncio(n) for n in range(24)]
    for raw in itens[:13]:
        raw["listing"]["pricingInfos"] = []  # sem preço = inválido
    rodada = rodar(conn, busca, Rede(itens))
    assert rodada.invalidos == 13 and rodada.run.itens == 11
    assert rodada.run.erro == "schema"


def test_poucos_invalidos_nao_e_erro(conn, busca):
    itens = [anuncio(n) for n in range(24)]
    itens[0]["listing"]["pricingInfos"] = []
    rodada = rodar(conn, busca, Rede(itens))
    assert rodada.invalidos == 1 and rodada.run.erro is None


def test_resposta_vazia_nao_e_erro(conn, busca):
    rodada = rodar(conn, busca, Rede([]))
    assert rodada.run.itens == 0 and rodada.run.erro is None
    assert runs(conn)[0]["itens"] == 0


def test_dry_run_nao_grava_anuncios(conn, busca):
    rede = Rede([anuncio(n) for n in range(24 * 3)])
    rodada = rodar(conn, busca, rede, dry_run=True)
    assert rede.paginas_pedidas == [0]
    assert rodada.run.itens == 24
    assert conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0] == 0
    r = runs(conn)[0]
    assert r["dry_run"] == 1 and r["requisicoes"] == 1  # conta no teto diário


def test_upsert_atualiza_last_seen_e_preserva_first_seen(conn, busca):
    rodar(conn, busca, Rede([anuncio(n) for n in range(5)]))
    depois = AGORA + timedelta(hours=4)
    item = anuncio(0)
    item["listing"]["pricingInfos"][0]["price"] = 20000
    rodar(conn, busca, Rede([item]), quando=depois)
    linha = conn.execute("SELECT * FROM listings WHERE id='zap:1000'").fetchone()
    assert linha["preco"] == 20000
    assert datetime.fromisoformat(linha["first_seen"]) == AGORA
    assert datetime.fromisoformat(linha["last_seen"]) == depois


def test_ausente_vira_inativo_depois_de_3_rodadas(conn, busca):
    # Carga: anúncios 0..9 (0 é o mais novo).
    rodar(conn, busca, Rede([anuncio(n) for n in range(10)]))
    # Cada rodada traz 2 novos e depois os conhecidos 0..8, sem o 3 e sem o 9.
    # O 3 é mais novo que o mais antigo visto (8): deveria ter vindo, então conta
    # ausência. O 9 é mais antigo que tudo que a rodada cobriu: não conta.
    for k in range(1, 4):
        quando = AGORA + timedelta(hours=10 * k)
        novos = [anuncio(-(10 * k + j)) for j in range(2)]
        resto = [anuncio(n) for n in range(9) if n != 3]
        rodar(conn, busca, Rede(novos + resto), quando=quando)
        ativo3 = conn.execute("SELECT ativo FROM listings WHERE id='zap:1003'").fetchone()[0]
        assert ativo3 == (0 if k == 3 else 1)
    # O 9 não estava na janela (mais antigo que o mais antigo visto): continua ativo.
    assert conn.execute("SELECT ativo FROM listings WHERE id='zap:1009'").fetchone()[0] == 1


def test_ausencia_zera_quando_reaparece(conn, busca):
    rodar(conn, busca, Rede([anuncio(n) for n in range(5)]))
    rodar(conn, busca, Rede([anuncio(n) for n in range(5) if n != 2]),
          quando=AGORA + timedelta(hours=1))
    assert conn.execute(
        "SELECT rodadas_ausente FROM listings WHERE id='zap:1002'"
    ).fetchone()[0] == 1
    rodar(conn, busca, Rede([anuncio(n) for n in range(5)]), quando=AGORA + timedelta(hours=2))
    assert conn.execute(
        "SELECT rodadas_ausente, ativo FROM listings WHERE id='zap:1002'"
    ).fetchone()[:] == (0, 1)


def test_rodada_guarda_ultima_resposta(conn, busca):
    rodada = rodar(conn, busca, Rede([anuncio(n) for n in range(3)]), dry_run=True)
    assert '"listings"' in rodada.ultima_resposta
