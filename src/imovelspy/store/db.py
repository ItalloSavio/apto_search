"""Conexão SQLite e migrações numeradas.

Cada arquivo `migrations/NNNN_nome.sql` roda uma única vez, em ordem. A tabela
`schema_migrations` guarda quais já rodaram. Para mudar o schema, crie o próximo
número; nunca edite uma migração já aplicada.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path

from imovelspy.config import caminho_db

_PADRAO_MIGRACAO = re.compile(r"^(\d{4})_[\w-]+\.sql$")


def conectar(caminho: Path | str | None = None) -> sqlite3.Connection:
    caminho = Path(caminho) if caminho else caminho_db()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(caminho)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _migracoes() -> list[tuple[int, str, str]]:
    """Lista (versão, nome do arquivo, SQL) das migrações empacotadas, em ordem."""
    pasta = resources.files("imovelspy.store") / "migrations"
    achadas = []
    for arq in pasta.iterdir():
        m = _PADRAO_MIGRACAO.match(arq.name)
        if m:
            achadas.append((int(m.group(1)), arq.name, arq.read_text(encoding="utf-8")))
    achadas.sort()
    versoes = [v for v, _, _ in achadas]
    if len(versoes) != len(set(versoes)):
        raise RuntimeError(f"número de migração repetido: {versoes}")
    return achadas


def migrar(conn: sqlite3.Connection) -> list[str]:
    """Aplica as migrações pendentes. Devolve os nomes das que rodaram agora."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " versao INTEGER PRIMARY KEY, nome TEXT NOT NULL, aplicada_em TEXT NOT NULL)"
    )
    conn.commit()
    feitas = {r[0] for r in conn.execute("SELECT versao FROM schema_migrations")}
    aplicadas = []
    for versao, nome, sql in _migracoes():
        if versao in feitas:
            continue
        agora = datetime.now(UTC).isoformat()
        # executescript faz COMMIT antes de rodar; o BEGIN/COMMIT explícito deixa
        # a migração e o registro dela atômicos: ou entra tudo, ou nada.
        try:
            conn.executescript(
                "BEGIN;\n"
                f"{sql}\n"
                f"INSERT INTO schema_migrations (versao, nome, aplicada_em) "
                f"VALUES ({versao}, '{nome}', '{agora}');\n"
                "COMMIT;"
            )
        except sqlite3.Error:
            if conn.in_transaction:
                conn.rollback()
            raise
        aplicadas.append(nome)
    return aplicadas


def init_db(caminho: Path | str | None = None) -> tuple[Path, list[str]]:
    """Cria o banco (se preciso) e aplica migrações. Idempotente."""
    caminho = Path(caminho) if caminho else caminho_db()
    conn = conectar(caminho)
    try:
        aplicadas = migrar(conn)
    finally:
        conn.close()
    return caminho, aplicadas


def tabelas(conn: sqlite3.Connection) -> list[str]:
    return [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
