from datetime import UTC, datetime, timedelta

from imovelspy.models import SourceRun
from imovelspy.store import repo
from imovelspy.store.db import conectar, init_db, migrar, tabelas
from tests.conftest import RAIZ

RAIZ_MIGRACOES = RAIZ / "src" / "imovelspy" / "store" / "migrations"

TABELAS_DA_ARQUITETURA = {
    "listings", "clusters", "price_history", "bairro_stats", "scores",
    "alerts", "user_status", "feedback_events", "source_runs",
}


def test_init_cria_todas_as_tabelas(tmp_path):
    caminho, aplicadas = init_db(tmp_path / "sub" / "apto.db")
    assert caminho.exists()
    assert aplicadas[:2] == ["0001_init.sql", "0002_publicacao_e_ausencia.sql"]
    assert aplicadas == sorted(aplicadas)
    conn = conectar(caminho)
    assert set(tabelas(conn)) >= TABELAS_DA_ARQUITETURA
    assert "schema_migrations" in tabelas(conn)


def test_init_e_idempotente(db_tmp):
    conn = conectar(db_tmp)
    assert migrar(conn) == []
    n = conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0]
    assert n == len(list((RAIZ_MIGRACOES).glob("[0-9][0-9][0-9][0-9]_*.sql")))


def test_listings_tem_os_campos_do_modelo(db_tmp):
    from imovelspy.models import Listing

    conn = conectar(db_tmp)
    colunas = {r["name"] for r in conn.execute("PRAGMA table_info(listings)")}
    # rodadas_ausente é controle interno do banco (ADR 0003), não vem do coletor.
    assert colunas == set(Listing.model_fields) | {"rodadas_ausente"}


def test_listings_rejeita_anunciante_tipo_invalido(db_tmp):
    import sqlite3

    import pytest

    conn = conectar(db_tmp)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO listings (id, portal, url, anunciante_tipo, first_seen, last_seen)"
            " VALUES ('zap:1', 'zap', 'u', 'corretor', 'x', 'x')"
        )


def test_suspensao_e_teto_diario(db_tmp):
    conn = conectar(db_tmp)
    agora = datetime.now(UTC)
    repo.salvar_source_run(conn, SourceRun(portal="zap", inicio=agora, requisicoes=7))
    repo.salvar_source_run(
        conn, SourceRun(portal="zap", inicio=agora, requisicoes=10, carga_inicial=True)
    )
    repo.salvar_source_run(
        conn, SourceRun(portal="zap", inicio=agora - timedelta(days=2), requisicoes=20)
    )
    assert repo.requisicoes_hoje(conn, "zap", agora) == 7  # ignora carga inicial e outros dias

    assert repo.suspenso_ate(conn, "zap", 24, agora) is None
    run = SourceRun(portal="olx", inicio=agora - timedelta(hours=1), bloqueio="403")
    repo.salvar_source_run(conn, run)
    ate = repo.suspenso_ate(conn, "olx", 24, agora)
    assert ate is not None and ate > agora
    assert repo.suspenso_ate(conn, "olx", 24, agora + timedelta(hours=24)) is None
