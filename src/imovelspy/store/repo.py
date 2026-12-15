"""Consultas e gravações no banco: `source_runs` e `listings`.

É aqui que moram as regras de coleta que precisam sobreviver entre rodadas:
quantas requisições o portal já recebeu hoje e se ele está suspenso por bloqueio.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from imovelspy.models import Listing, SourceRun


def _iso(dt: datetime | None) -> str | None:
    """Sempre em UTC, para que comparar strings ISO no SQL seja comparar datas."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat(timespec="microseconds")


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
        int(run.dry_run),
        run.bloqueio,
        run.erro,
    )
    if run.id is None:
        cur = conn.execute(
            "INSERT INTO source_runs (portal, inicio, fim, itens, novos, requisicoes,"
            " carga_inicial, dry_run, bloqueio, erro) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            valores,
        )
        run.id = cur.lastrowid
    else:
        conn.execute(
            "UPDATE source_runs SET portal=?, inicio=?, fim=?, itens=?, novos=?,"
            " requisicoes=?, carga_inicial=?, dry_run=?, bloqueio=?, erro=? WHERE id=?",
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


# --- listings ---------------------------------------------------------------

# Campos que o coletor traz e que a rodada sobrescreve a cada vez que vê o anúncio.
# first_seen, cluster_id e rodadas_ausente são do nosso lado e não vêm daqui.
_CAMPOS_DO_PORTAL = (
    "portal", "url", "titulo", "bairro", "bairro_norm", "lat", "lon", "preco",
    "condominio", "iptu", "area_m2", "quartos", "banheiros", "vagas", "elevador",
    "descricao", "fotos", "anunciante_tipo", "publicado_em",
)


def _valor_sql(campo: str, valor: object) -> object:
    if campo == "fotos":
        return json.dumps(valor, ensure_ascii=False)
    if isinstance(valor, bool):
        return int(valor)
    if isinstance(valor, datetime):
        return _iso(valor)
    return valor


def portal_vazio(conn: sqlite3.Connection, portal: str) -> bool:
    """Sem nenhum anúncio do portal no banco: a próxima rodada é a carga inicial."""
    linha = conn.execute("SELECT 1 FROM listings WHERE portal=? LIMIT 1", (portal,)).fetchone()
    return linha is None


def ids_conhecidos(conn: sqlite3.Connection, portal: str) -> set[str]:
    return {r[0] for r in conn.execute("SELECT id FROM listings WHERE portal=?", (portal,))}


def upsert_listings(
    conn: sqlite3.Connection, listings: Iterable[Listing], quando: datetime | None = None
) -> int:
    """Insere os novos e atualiza os já vistos (last_seen, ativo=1). Devolve quantos novos."""
    quando_iso = _iso(quando or agora())
    novos = 0
    colunas = ", ".join(_CAMPOS_DO_PORTAL)
    marcas = ", ".join("?" for _ in _CAMPOS_DO_PORTAL)
    atualiza = ", ".join(f"{c}=excluded.{c}" for c in _CAMPOS_DO_PORTAL)
    for item in listings:
        existe = conn.execute("SELECT 1 FROM listings WHERE id=?", (item.id,)).fetchone()
        valores = [_valor_sql(c, getattr(item, c)) for c in _CAMPOS_DO_PORTAL]
        conn.execute(
            f"INSERT INTO listings (id, {colunas}, first_seen, last_seen, ativo, rodadas_ausente)"
            f" VALUES (?, {marcas}, ?, ?, 1, 0)"
            f" ON CONFLICT(id) DO UPDATE SET {atualiza},"
            " last_seen=excluded.last_seen, ativo=1, rodadas_ausente=0",
            (item.id, *valores, quando_iso, quando_iso),
        )
        if not existe:
            novos += 1
    conn.commit()
    return novos


def marcar_ausentes(
    conn: sqlite3.Connection,
    portal: str,
    vistos: set[str],
    corte: datetime,
    rodadas_para_inativar: int,
) -> int:
    """Conta ausência só de quem deveria ter aparecido (ADR 0003).

    A busca vem ordenada por data de publicação, então a rodada cobriu tudo que foi
    publicado a partir de `corte` (o anúncio mais antigo que ela viu). Um anúncio
    ativo publicado depois do corte que não veio saiu da busca. Depois de
    `rodadas_para_inativar` rodadas seguidas assim, vira inativo. Devolve quantos
    foram desativados agora.
    """
    candidatos = [
        r[0]
        for r in conn.execute(
            "SELECT id FROM listings WHERE portal=? AND ativo=1 AND publicado_em >= ?",
            (portal, _iso(corte)),
        )
        if r[0] not in vistos
    ]
    desativados = 0
    for id_ in candidatos:
        conn.execute(
            "UPDATE listings SET rodadas_ausente = rodadas_ausente + 1 WHERE id=?", (id_,)
        )
        cur = conn.execute(
            "UPDATE listings SET ativo=0 WHERE id=? AND rodadas_ausente >= ?",
            (id_, rodadas_para_inativar),
        )
        desativados += cur.rowcount
    conn.commit()
    return desativados
