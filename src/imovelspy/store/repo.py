"""Consultas e gravações no banco. Por enquanto só `source_runs`.

É aqui que moram as regras de coleta que precisam sobreviver entre rodadas:
quantas requisições o portal já recebeu hoje e se ele está suspenso por bloqueio.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

from imovelspy.models import SourceRun


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def agora() -> datetime:
    return datetime.now(UTC)


def salvar_source_run(conn: sqlite3.Connection, run: SourceRun) -> int:
    """Insere a rodada (se não tem id) ou atualiza. Devolve o id."""
    valores = (
        run.portal,
        _iso(run.inicio),
        _iso(run.fim),
        run.itens,
        run.novos,
        run.requisicoes,
        int(run.carga_inicial),
        run.bloqueio,
        run.erro,
    )
    if run.id is None:
        cur = conn.execute(
            "INSERT INTO source_runs (portal, inicio, fim, itens, novos, requisicoes,"
            " carga_inicial, bloqueio, erro) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            valores,
        )
        run.id = cur.lastrowid
    else:
        conn.execute(
            "UPDATE source_runs SET portal=?, inicio=?, fim=?, itens=?, novos=?,"
            " requisicoes=?, carga_inicial=?, bloqueio=?, erro=? WHERE id=?",
            (*valores, run.id),
        )
    conn.commit()
    return run.id


def requisicoes_hoje(conn: sqlite3.Connection, portal: str, ref: datetime | None = None) -> int:
    """Requisições ao portal no dia (local) de `ref`, sem contar carga inicial."""
    ref = (ref or agora()).astimezone()
    inicio_dia = ref.replace(hour=0, minute=0, second=0, microsecond=0)
    fim_dia = inicio_dia + timedelta(days=1)
    total = 0
    for (inicio, req) in conn.execute(
        "SELECT inicio, requisicoes FROM source_runs WHERE portal=? AND carga_inicial=0",
        (portal,),
    ):
        quando = datetime.fromisoformat(inicio).astimezone()
        if inicio_dia <= quando < fim_dia:
            total += req
    return total


def suspenso_ate(
    conn: sqlite3.Connection, portal: str, horas: float, ref: datetime | None = None
) -> datetime | None:
    """Se o último bloqueio do portal foi há menos de `horas`, devolve até quando vale."""
    ref = ref or agora()
    linha = conn.execute(
        "SELECT COALESCE(fim, inicio) FROM source_runs WHERE portal=? AND bloqueio IS NOT NULL"
        " ORDER BY id DESC LIMIT 1",
        (portal,),
    ).fetchone()
    if not linha:
        return None
    ate = datetime.fromisoformat(linha[0]) + timedelta(hours=horas)
    return ate if ate > ref else None


def ultima_rodada(conn: sqlite3.Connection, portal: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM source_runs WHERE portal=? ORDER BY id DESC LIMIT 1", (portal,)
    ).fetchone()
