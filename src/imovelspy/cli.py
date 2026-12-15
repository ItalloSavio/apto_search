"""Linha de comando: `imovelspy scrape | run | serve | db init`."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from imovelspy.config import ConfigInvalida, caminho_db, carregar_busca, carregar_env, porta_api
from imovelspy.models import BuscaConfig
from imovelspy.sites import SITES

app = typer.Typer(help="Coletor do Apto Hunter.", no_args_is_help=True)
db_app = typer.Typer(help="Banco SQLite.", no_args_is_help=True)
app.add_typer(db_app, name="db")

OpcaoConfig = Annotated[
    Path | None, typer.Option("--config", help="Caminho do busca.yaml.")
]


def _busca(config: Path | None) -> BuscaConfig:
    carregar_env()
    try:
        return carregar_busca(config)
    except ConfigInvalida as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(2) from e


def _plano(busca: BuscaConfig, site: str) -> str:
    c = busca.coleta
    f = busca.filtros
    return (
        f"[{site}] {busca.tipo} à {busca.negocio} em {busca.cidade.nome}: "
        f"preço até {f.preco_max}, quartos >= {f.quartos_min}, ordem {c.ordenacao}; "
        f"até {c.paginas_por_rodada_max} páginas (carga inicial {c.paginas_carga_inicial_max}), "
        f"pausa {c.pausa_entre_paginas_s[0]:g}-{c.pausa_entre_paginas_s[1]:g}s, "
        f"teto {c.requisicoes_por_dia_max} req/dia"
    )


@app.command()
def scrape(
    site: Annotated[str, typer.Option("--site", help="Portal: zap ou olx.")],
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Mostra o plano, sem requisição.")
    ] = False,
    config: OpcaoConfig = None,
) -> None:
    """Coleta um portal e mostra os anúncios normalizados (sem gravar)."""
    busca = _busca(config)
    if site not in busca.coleta.portais:
        typer.secho(f"portal '{site}' não está em coleta.portais", fg=typer.colors.RED, err=True)
        raise typer.Exit(2)
    typer.echo(_plano(busca, site))
    if dry_run:
        typer.echo("dry-run: nenhuma requisição feita.")
        return
    if site not in SITES:
        typer.secho(f"coletor '{site}' ainda não implementado.", fg=typer.colors.YELLOW, err=True)
        raise typer.Exit(1)
    raise NotImplementedError  # pragma: no cover  (Fase 2)


@app.command()
def run(config: OpcaoConfig = None) -> None:
    """Roda coleta + pipeline em todos os portais, um por vez."""
    busca = _busca(config)
    faltando = [p for p in busca.coleta.portais if p not in SITES]
    if faltando:
        typer.secho(
            f"coletores ainda não implementados: {', '.join(faltando)}. Nada a fazer.",
            fg=typer.colors.YELLOW,
        )
        return
    raise NotImplementedError  # pragma: no cover  (Fase 3)


@app.command()
def serve(
    host: Annotated[str, typer.Option(help="Endereço. Padrão: só a máquina local.")] = "127.0.0.1",
    port: Annotated[
        int | None, typer.Option(help="Porta. Padrão: IMOVELSPY_PORT ou 8787.")
    ] = None,
) -> None:
    """Sobe o serviço HTTP (FastAPI) para o n8n."""
    import uvicorn

    from imovelspy.api import create_app

    carregar_env()
    uvicorn.run(create_app(), host=host, port=port or porta_api())


@db_app.command("init")
def db_init(
    caminho: Annotated[
        Path | None, typer.Option("--db", help="Padrão: IMOVELSPY_DB ou data/apto.db")
    ] = None,
) -> None:
    """Cria o banco e aplica as migrações pendentes. Pode rodar de novo sem risco."""
    from imovelspy.store.db import conectar, init_db, tabelas

    carregar_env()
    destino, aplicadas = init_db(caminho or caminho_db())
    conn = conectar(destino)
    try:
        nomes = tabelas(conn)
    finally:
        conn.close()
    typer.echo(f"banco: {destino}")
    typer.echo(f"migrações aplicadas agora: {', '.join(aplicadas) or 'nenhuma (já em dia)'}")
    typer.echo(f"tabelas: {', '.join(nomes)}")


if __name__ == "__main__":  # pragma: no cover
    app()
