"""Uma rodada de coleta em um portal, com a regra de paginação do CLAUDE.md.

Ordem de uma rodada:
1. Portal suspenso por bloqueio nas últimas 24 h? Não faz nada.
2. Banco vazio para o portal? É a carga inicial (até 10 páginas, sem teto diário).
   Senão, rodada normal (até 5 páginas, para no primeiro anúncio já visto).
3. Página a página: busca, normaliza, valida o mínimo (id, url, preço).
4. Grava os anúncios (upsert) e marca ausentes (ADR 0003).
5. Grava a rodada em `source_runs`, inclusive quando deu bloqueio ou erro.
"""

from __future__ import annotations

import logging
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from imovelspy.http import PortalBloqueou, SessaoPortal, TetoDiarioAtingido
from imovelspy.models import BuscaConfig, Listing, SourceRun
from imovelspy.sites.base import ErroSchema, Site
from imovelspy.store import repo

log = logging.getLogger(__name__)

LIMITE_INVALIDOS = 0.5  # mais da metade inválida = o portal mudou o formato


@dataclass
class Rodada:
    run: SourceRun
    listings: list[Listing] = field(default_factory=list)
    invalidos: int = 0
    paginas: int = 0
    desativados: int = 0
    suspenso_ate: datetime | None = None
    motivo_parada: str = ""
    novos_ids: list[str] = field(default_factory=list)  # gravados pela 1ª vez agora
    ultima_resposta: str | None = None  # para renovar fixture (scrape --salvar-resposta)


def valido(item: Listing) -> bool:
    """Mínimo obrigatório para guardar o anúncio."""
    return bool(item.id and item.url and item.preco)


def coletar_portal(
    conn: sqlite3.Connection,
    site_cls: type[Site],
    busca: BuscaConfig,
    *,
    dry_run: bool = False,
    sessao_http: Any | None = None,
    dormir: Callable[[float], None] = time.sleep,
    agora: Callable[[], datetime] = repo.agora,
) -> Rodada:
    """Roda um portal. `dry_run` busca só a 1ª página e não grava anúncios.

    `sessao_http` e `dormir` existem para os testes trocarem a rede e as pausas.
    """
    c = busca.coleta
    portal = site_cls.name
    inicio = agora()
    run = SourceRun(portal=portal, inicio=inicio, dry_run=dry_run)
    rodada = Rodada(run=run)

    ate = repo.suspenso_ate(conn, portal, c.suspensao_bloqueio_h, inicio)
    if ate:
        rodada.suspenso_ate = ate
        rodada.motivo_parada = "suspenso"
        log.warning("%s suspenso até %s; rodada pulada", portal, ate.isoformat())
        return rodada  # não grava: não houve requisição

    run.carga_inicial = not dry_run and repo.portal_vazio(conn, portal)
    max_paginas = (
        1 if dry_run
        else c.paginas_carga_inicial_max if run.carga_inicial
        else c.paginas_por_rodada_max
    )
    conhecidos = repo.ids_conhecidos(conn, portal)
    total_crus = 0

    sessao = SessaoPortal(
        portal, c,
        requisicoes_hoje=repo.requisicoes_hoje(conn, portal, inicio),
        carga_inicial=run.carga_inicial,
        dormir=dormir,
        sessao=sessao_http,
    )
    site = site_cls(sessao)
    try:
        for pagina in range(max_paginas):
            crus = site.search(busca, pagina)
            rodada.paginas += 1
            total_crus += len(crus)
            bons, ruins = _normalizar(site, crus)
            rodada.listings.extend(bons)
            rodada.invalidos += ruins
            if crus and ruins / len(crus) > LIMITE_INVALIDOS:
                run.erro = "schema"
                rodada.motivo_parada = "schema"
                break
            # Só página vazia encerra: a glue-api às vezes devolve menos que o pedido
            # (21 de 24 no teste real da Fase 2) mesmo com milhares de resultados.
            if not crus:
                rodada.motivo_parada = "fim_da_busca"
                break
            if any(item.id in conhecidos for item in bons):
                rodada.motivo_parada = "achou_conhecido"
                break
        else:
            rodada.motivo_parada = "teto_de_paginas"
    except PortalBloqueou as e:
        run.bloqueio = e.motivo
        run.erro = f"bloqueio {e.motivo}"
        rodada.motivo_parada = "bloqueio"
        log.error("%s; portal suspenso por %sh", e, c.suspensao_bloqueio_h)
    except TetoDiarioAtingido as e:
        run.erro = "teto_diario"
        rodada.motivo_parada = "teto_diario"
        log.warning("%s", e)
    except ErroSchema as e:
        run.erro = "schema"
        rodada.motivo_parada = "schema"
        log.error("%s", e)
    except Exception as e:  # rede caiu depois dos retries, 5xx, etc.
        run.erro = f"{type(e).__name__}: {e}"[:300]
        rodada.motivo_parada = "erro"
        log.exception("%s: erro na rodada", portal)
    finally:
        sessao.close()
    rodada.ultima_resposta = sessao.ultima_resposta

    # Mesmo id em duas páginas (anúncio publicado durante a paginação): fica o primeiro.
    unicos = {}
    for item in rodada.listings:
        unicos.setdefault(item.id, item)
    rodada.listings = list(unicos.values())

    if total_crus and rodada.invalidos / total_crus > LIMITE_INVALIDOS:
        run.erro = "schema"

    run.itens = len(rodada.listings)
    run.requisicoes = sessao.requisicoes
    if dry_run:
        run.novos = sum(1 for item in rodada.listings if item.id not in conhecidos)
    else:
        rodada.novos_ids = repo.upsert_listings(conn, rodada.listings, inicio)
        run.novos = len(rodada.novos_ids)
        rodada.desativados = _marcar_ausentes(conn, rodada, c.rodadas_para_inativar)
    run.fim = agora()
    repo.salvar_source_run(conn, run)  # a linha com `bloqueio` é o que suspende o portal
    if run.bloqueio:
        rodada.suspenso_ate = repo.suspenso_ate(conn, portal, c.suspensao_bloqueio_h, run.fim)
    return rodada


def _normalizar(site: Site, crus: list[dict[str, Any]]) -> tuple[list[Listing], int]:
    bons, ruins = [], 0
    for raw in crus:
        try:
            item = site.normalize(raw)
        except Exception as e:  # campo obrigatório faltando ou tipo absurdo
            log.debug("%s: anúncio inválido (%s)", site.name, e)
            ruins += 1
            continue
        if valido(item):
            bons.append(item)
        else:
            ruins += 1
    return bons, ruins


def _marcar_ausentes(conn: sqlite3.Connection, rodada: Rodada, rodadas: int) -> int:
    """Só quando a rodada terminou sem erro: só aí a janela coberta é confiável."""
    if rodada.run.erro or not rodada.listings:
        return 0
    datas = [i.publicado_em for i in rodada.listings if i.publicado_em]
    if not datas:
        return 0
    vistos = {i.id for i in rodada.listings}
    return repo.marcar_ausentes(conn, rodada.run.portal, vistos, min(datas), rodadas)
