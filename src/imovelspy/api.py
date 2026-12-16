"""Serviço HTTP que o n8n chama. O n8n só agenda e repassa; quem decide é daqui.

Rotas:
- GET  /health               status de cada fonte (sem token)
- POST /runs                 coleta + filtro + fila de alertas; avisa bloqueio no Telegram
- POST /alerts/send          envia a fila para o Telegram
- GET  /alerts/pending       alertas na fila, com o texto pronto (para conferir)
- POST /alerts/{id}/sent     marca um alerta como enviado (envio feito por fora)
- POST /feedback             clique num botão (update do Telegram) ou {cluster_id, acao}

Com `ouvir_cliques=True` (o `imovelspy serve` liga), uma thread busca os cliques
direto no Telegram por long polling (ADR 0006); o n8n não precisa de credencial.

Se `IMOVELSPY_API_TOKEN` estiver no .env, toda rota menos /health exige o header
`X-Imovelspy-Token` com esse valor.
"""

from __future__ import annotations

import logging
import os
import secrets
import sqlite3
import threading
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Body, FastAPI, Header, HTTPException

from imovelspy import __version__, alertas, envio
from imovelspy.cliques import OuvinteCliques
from imovelspy.coleta import Rodada, coletar_portal
from imovelspy.config import ConfigInvalida, caminho_db, carregar_busca
from imovelspy.http import pausa_entre_portais
from imovelspy.models import BuscaConfig
from imovelspy.pipeline.filters import Filtro
from imovelspy.pipeline.geo import carregar_centroides
from imovelspy.sites import SITES
from imovelspy.store import repo
from imovelspy.store.db import conectar, migrar
from imovelspy.telegram import Telegram, TelegramErro, TelegramNaoConfigurado

log = logging.getLogger(__name__)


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
        migrar(conn)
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


def aviso_da_rodada(rodada: Rodada) -> str | None:
    """Texto para o Telegram quando a rodada precisa da atenção do usuário."""
    r = rodada.run
    nome = alertas.PORTAIS.get(r.portal, r.portal)
    if r.bloqueio:
        ate = f" até {rodada.suspenso_ate.astimezone():%d/%m %H:%M}" if rodada.suspenso_ate else ""
        return (
            f"🚨 <b>{nome} bloqueou</b> ({r.bloqueio}). Portal suspenso{ate}, sem nova "
            "tentativa. Ver docs/manutencao.md, \"Portal devolveu 403, 429 ou captcha\"."
        )
    if r.erro == "schema":
        return (
            f"⚠️ <b>{nome}: o formato da resposta mudou</b> (erro de schema). Coletor "
            "precisa de ajuste: ver docs/manutencao.md, \"Campo novo ou renomeado\"."
        )
    if r.erro and r.erro != "teto_diario":
        return f"⚠️ <b>{nome}: erro na rodada</b>: {r.erro}"
    return None


def rodar_portais(
    conn: sqlite3.Connection,
    b: BuscaConfig,
    cents: Any,
    sites: list[str],
    **extras: Any,
) -> dict[str, Any]:
    """Coleta cada portal (um por vez, com pausa entre eles) e enfileira os alertas.

    `extras` repassa `sessao_http`/`dormir` dos testes. Devolve o resumo e os avisos.
    """
    dormir = {"dormir": extras["dormir"]} if "dormir" in extras else {}
    resultado: dict[str, Any] = {"portais": {}, "avisos": [], "avisos_enviados": 0}
    for n, site in enumerate(sites):
        if n:
            pausa_entre_portais(b.coleta, **dormir)
        rodada = coletar_portal(conn, SITES[site], b, **extras)
        fila = alertas.enfileirar_novos(conn, b, cents, rodada.novos_ids)
        resultado["portais"][site] = {
            "parada": rodada.motivo_parada,
            "paginas": rodada.paginas,
            "itens": rodada.run.itens,
            "novos": rodada.run.novos,
            "passaram": fila.passaram,
            "enfileirados": fila.enfileirados,
            "erro": rodada.run.erro,
            "suspenso_ate": rodada.suspenso_ate.isoformat() if rodada.suspenso_ate else None,
        }
        aviso = aviso_da_rodada(rodada)
        if aviso:
            resultado["avisos"].append(aviso)
    return resultado


def create_app(
    db: Path | str | None = None,
    config: Path | str | None = None,
    centroides: Path | str | None = None,
    *,
    telegram: Callable[[], Telegram] | None = None,
    sessao_http: Any | None = None,
    dormir: Callable[[float], None] | None = None,
    ouvir_cliques: bool = False,
) -> FastAPI:
    """`telegram`, `sessao_http` e `dormir` existem para os testes trocarem o mundo real."""
    db_path = Path(db) if db else caminho_db()
    config_path = Path(config) if config else None
    fabrica_tg = telegram or Telegram.do_env
    estado: dict[str, Any] = {"ouvinte": None}

    @asynccontextmanager
    async def ciclo(app: FastAPI) -> AsyncIterator[None]:
        if ouvir_cliques:
            try:
                fabrica_tg()  # confere se o .env tem o Telegram antes de ligar a thread
                estado["ouvinte"] = OuvinteCliques(db_path, config_path, centroides, fabrica_tg)
                estado["ouvinte"].iniciar()
            except TelegramNaoConfigurado as e:
                log.warning("ouvinte de cliques não ligado: %s", e)
        yield
        if estado["ouvinte"]:
            estado["ouvinte"].parar()

    app = FastAPI(title="imovelspy", version=__version__, lifespan=ciclo)
    trava_rodada = threading.Lock()
    trava_envio = threading.Lock()
    extras: dict[str, Any] = {}
    if dormir is not None:
        extras["dormir"] = dormir

    def busca() -> BuscaConfig:
        try:
            return carregar_busca(config_path)
        except ConfigInvalida as e:
            raise HTTPException(500, str(e)) from e

    def tg() -> Telegram:
        try:
            return fabrica_tg()
        except TelegramNaoConfigurado as e:
            raise HTTPException(503, str(e)) from e

    @contextmanager
    def conexao() -> Iterator[sqlite3.Connection]:
        conn = conectar(db_path)
        try:
            migrar(conn)
            yield conn
        finally:
            conn.close()

    def checar_token(token: str | None) -> None:
        esperado = os.environ.get("IMOVELSPY_API_TOKEN", "").strip()
        if esperado and not secrets.compare_digest(token or "", esperado):
            raise HTTPException(401, "token inválido")

    @app.get("/health")
    def health() -> dict[str, Any]:
        """Status de cada fonte: última rodada, suspensão e requisições do dia."""
        fontes, erro_config = _status_fontes(db_path, config_path)
        return {
            "status": "erro" if erro_config else "ok",
            "versao": __version__,
            "db_existe": db_path.exists(),
            "erro_config": erro_config,
            "ouvinte_cliques": (
                {"ligado": estado["ouvinte"].vivo, "processados": estado["ouvinte"].processados}
                if estado["ouvinte"] else {"ligado": False}
            ),
            "fontes": fontes,
        }

    @app.post("/runs")
    def runs(
        corpo: Annotated[dict[str, Any] | None, Body()] = None,
        x_imovelspy_token: Annotated[str | None, Header()] = None,
    ) -> dict[str, Any]:
        """Coleta os portais (um por vez), filtra os novos e põe na fila de alertas."""
        checar_token(x_imovelspy_token)
        b = busca()
        pedidos = (corpo or {}).get("sites") or b.coleta.portais
        sites = [s for s in b.coleta.portais if s in pedidos and s in SITES]
        if not trava_rodada.acquire(blocking=False):
            raise HTTPException(409, "já existe uma rodada em andamento")
        try:
            with conexao() as conn:
                resultado = rodar_portais(
                    conn, b, carregar_centroides(centroides), sites,
                    sessao_http=sessao_http, **extras,
                )
            for aviso in resultado["avisos"]:
                try:
                    tg().enviar_texto(aviso)
                    resultado["avisos_enviados"] += 1
                except (HTTPException, TelegramErro) as e:
                    log.error("aviso não enviado: %s", getattr(e, "detail", e))
            return resultado
        finally:
            trava_rodada.release()

    @app.post("/alerts/send")
    def alerts_send(
        corpo: Annotated[dict[str, Any] | None, Body()] = None,
        x_imovelspy_token: Annotated[str | None, Header()] = None,
    ) -> dict[str, Any]:
        """Envia até `limite` (padrão 20) alertas pendentes."""
        checar_token(x_imovelspy_token)
        limite = int((corpo or {}).get("limite") or 20)
        b, cliente = busca(), tg()
        if not trava_envio.acquire(blocking=False):
            raise HTTPException(409, "já existe um envio em andamento")
        try:
            with conexao() as conn:
                res = envio.enviar_pendentes(
                    conn, b, carregar_centroides(centroides), cliente, limite=limite, **extras
                )
            return {"enviados": res.enviados, "erros": res.erros, "restantes": res.restantes}
        finally:
            trava_envio.release()

    @app.get("/alerts/pending")
    def alerts_pending(x_imovelspy_token: Annotated[str | None, Header()] = None) -> list[dict]:
        checar_token(x_imovelspy_token)
        b = busca()
        filtro = Filtro(b, carregar_centroides(centroides))
        saida = []
        with conexao() as conn:
            for a in repo.alertas_pendentes(conn):
                item = repo.ler_listing(conn, a["listing_id"])
                if item is None:
                    continue
                status = repo.status_atual(conn, a["cluster_id"])
                saida.append({
                    "id": a["id"],
                    "cluster_id": a["cluster_id"],
                    "listing_id": a["listing_id"],
                    "tipo": a["tipo"],
                    "texto": alertas.formatar(item, filtro.avaliar(item), status),
                    "fotos": alertas.fotos(item),
                    "teclado": alertas.teclado(a["cluster_id"], status),
                    "erro": a["erro"],
                })
        return saida

    @app.post("/alerts/{alerta_id}/sent")
    def alerts_sent(
        alerta_id: int,
        corpo: Annotated[dict[str, Any], Body()],
        x_imovelspy_token: Annotated[str | None, Header()] = None,
    ) -> dict[str, Any]:
        checar_token(x_imovelspy_token)
        with conexao() as conn:
            if repo.ler_alerta(conn, alerta_id) is None:
                raise HTTPException(404, "alerta não existe")
            repo.marcar_alerta_enviado(conn, alerta_id, int(corpo["telegram_message_id"]))
        return {"ok": True}

    @app.post("/feedback")
    def feedback(
        corpo: Annotated[dict[str, Any], Body()],
        x_imovelspy_token: Annotated[str | None, Header()] = None,
    ) -> dict[str, Any]:
        """Update do Telegram (com callback_query) ou, direto, {cluster_id, acao}."""
        checar_token(x_imovelspy_token)
        b = busca()
        with conexao() as conn:
            if "callback_query" in corpo or "update_id" in corpo:
                return envio.processar_clique(
                    conn, b, carregar_centroides(centroides), tg(), corpo
                )
            acao = corpo.get("acao")
            cluster = corpo.get("cluster_id")
            if acao not in alertas.ACOES or not isinstance(cluster, int):
                raise HTTPException(422, f"acao deve ser uma de {sorted(alertas.ACOES)}")
            if repo.listing_do_cluster(conn, cluster) is None:
                raise HTTPException(404, "cluster não existe")
            mudou = repo.registrar_feedback(conn, cluster, acao)
            return {"ok": True, "cluster_id": cluster, "status": acao, "evento": mudou}

    return app
