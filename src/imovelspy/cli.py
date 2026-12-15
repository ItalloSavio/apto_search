"""Linha de comando: `imovelspy scrape | run | serve | db init`."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from imovelspy.coleta import Rodada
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


def _tabela(rodada: Rodada, limite: int = 30) -> None:
    def fmt(v: object, casas: int = 0) -> str:
        if v is None:
            return "-"
        if isinstance(v, float):
            return f"{v:,.{casas}f}".replace(",", ".")
        return str(v)

    linhas = [("id", "bairro", "preço", "m²", "qt", "bh", "vg", "publicado")]
    for i in rodada.listings[:limite]:
        linhas.append((
            i.id, (i.bairro or "-")[:22], fmt(i.preco), fmt(i.area_m2), fmt(i.quartos),
            fmt(i.banheiros), fmt(i.vagas),
            i.publicado_em.astimezone().strftime("%d/%m %H:%M") if i.publicado_em else "-",
        ))
    larguras = [max(len(str(linha[k])) for linha in linhas) for k in range(len(linhas[0]))]
    for linha in linhas:
        typer.echo("  ".join(str(v).ljust(w) for v, w in zip(linha, larguras, strict=True)))
    if len(rodada.listings) > limite:
        typer.echo(f"... e mais {len(rodada.listings) - limite}")


def _resumo(rodada: Rodada) -> str:
    r = rodada.run
    partes = [
        f"[{r.portal}]",
        "dry-run" if r.dry_run else ("carga inicial" if r.carga_inicial else "rodada normal"),
        f"páginas={rodada.paginas}", f"requisições={r.requisicoes}", f"itens={r.itens}",
        f"novos={r.novos}", f"inválidos={rodada.invalidos}",
        f"desativados={rodada.desativados}", f"parada={rodada.motivo_parada}",
    ]
    if r.erro:
        partes.append(f"ERRO={r.erro}")
    if rodada.suspenso_ate:
        partes.append(f"suspenso até {rodada.suspenso_ate.astimezone():%d/%m %H:%M}")
    return " ".join(partes)


def _rodar(busca: BuscaConfig, site: str, dry_run: bool) -> Rodada:
    from imovelspy.coleta import coletar_portal
    from imovelspy.store.db import conectar, migrar

    conn = conectar(caminho_db())
    try:
        migrar(conn)
        return coletar_portal(conn, SITES[site], busca, dry_run=dry_run)
    finally:
        conn.close()


@app.command()
def scrape(
    site: Annotated[str, typer.Option("--site", help="Portal: zap ou olx.")],
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Só a 1ª página; mostra a tabela sem gravar anúncios."),
    ] = False,
    salvar_resposta: Annotated[
        Path | None,
        typer.Option("--salvar-resposta", help="Grava a resposta crua (só com --dry-run)."),
    ] = None,
    config: OpcaoConfig = None,
) -> None:
    """Roda a coleta de um portal e mostra os anúncios normalizados."""
    busca = _busca(config)
    if site not in busca.coleta.portais:
        typer.secho(f"portal '{site}' não está em coleta.portais", fg=typer.colors.RED, err=True)
        raise typer.Exit(2)
    typer.echo(_plano(busca, site))
    if site not in SITES:
        typer.secho(f"coletor '{site}' ainda não implementado.", fg=typer.colors.YELLOW, err=True)
        raise typer.Exit(1)
    if salvar_resposta and not dry_run:
        typer.secho("--salvar-resposta só vale com --dry-run", fg=typer.colors.RED, err=True)
        raise typer.Exit(2)
    rodada = _rodar(busca, site, dry_run)
    if salvar_resposta and rodada.ultima_resposta is not None:
        salvar_resposta.parent.mkdir(parents=True, exist_ok=True)
        salvar_resposta.write_text(rodada.ultima_resposta, encoding="utf-8")
        typer.echo(f"resposta crua gravada em {salvar_resposta} (tem dado pessoal: não versionar)")
    _tabela(rodada)
    typer.echo(_resumo(rodada))
    if rodada.run.erro or rodada.motivo_parada == "suspenso":
        raise typer.Exit(1)


@app.command()
def run(config: OpcaoConfig = None) -> None:
    """Roda a coleta em todos os portais, um por vez, com pausa entre eles."""
    from imovelspy.http import pausa_entre_portais

    busca = _busca(config)
    prontos = [p for p in busca.coleta.portais if p in SITES]
    faltando = [p for p in busca.coleta.portais if p not in SITES]
    if faltando:
        typer.secho(f"coletores ainda não implementados: {', '.join(faltando)}",
                    fg=typer.colors.YELLOW)
    for n, site in enumerate(prontos):
        if n:
            pausa_entre_portais(busca.coleta)
        typer.echo(_resumo(_rodar(busca, site, dry_run=False)))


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
