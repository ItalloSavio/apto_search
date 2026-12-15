"""Serviço HTTP que o n8n chama. Nesta fase só existe `/health`."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI

from imovelspy import __version__
from imovelspy.config import ConfigInvalida, caminho_db, carregar_busca
from imovelspy.store import repo
from imovelspy.store.db import conectar


def _status_fontes(db: Path, config: Path | None) -> tuple[dict[str, Any], str | None]:
    try:
        busca = carregar_busca(config)
    except ConfigInvalida as e:
        return {}, str(e)
    portais = busca.coleta.portais
    if not db.exists():
        return {p: {"ultima_rodada": None} for p in portais}, None
    fontes: dict[str, Any] = {}
    conn = conectar(db)
    try:
        for p in portais:
            ultima = repo.ultima_rodada(conn, p)
            ate = repo.suspenso_ate(conn, p, busca.coleta.suspensao_bloqueio_h)
            fontes[p] = {
                "ultima_rodada": dict(ultima) if ultima else None,
                "suspenso_ate": ate.isoformat() if ate else None,
                "requisicoes_hoje": repo.requisicoes_hoje(conn, p),
            }
    finally:
        conn.close()
    return fontes, None


def create_app(db: Path | str | None = None, config: Path | str | None = None) -> FastAPI:
    app = FastAPI(title="imovelspy", version=__version__)
    db_path = Path(db) if db else caminho_db()
    config_path = Path(config) if config else None

    @app.get("/health")
    def health() -> dict[str, Any]:
        """Status de cada fonte: última rodada, suspensão e requisições do dia."""
        fontes, erro_config = _status_fontes(db_path, config_path)
        return {
            "status": "erro" if erro_config else "ok",
            "versao": __version__,
            "db_existe": db_path.exists(),
            "erro_config": erro_config,
            "fontes": fontes,
        }

    return app
