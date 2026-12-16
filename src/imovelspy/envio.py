"""Envio da fila de alertas, avisos e tratamento do clique nos botões."""

from __future__ import annotations

import logging
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from imovelspy import alertas
from imovelspy.models import BuscaConfig
from imovelspy.pipeline.filters import Filtro
from imovelspy.pipeline.geo import Centroides
from imovelspy.store import repo
from imovelspy.telegram import Telegram, TelegramErro

log = logging.getLogger(__name__)


@dataclass
class ResultadoEnvio:
    enviados: int = 0
    erros: list[str] = field(default_factory=list)
    restantes: int = 0


def enviar_pendentes(
    conn: sqlite3.Connection,
    busca: BuscaConfig,
    centroides: Centroides,
    tg: Telegram,
    *,
    limite: int = 20,
    pausa_s: float = 1.0,
    dormir: Callable[[float], None] = time.sleep,
) -> ResultadoEnvio:
    """Envia até `limite` alertas pendentes: fotos (até 4) e depois o texto com botões.

    A foto é opcional: se falhar, o alerta segue só com o texto. O alerta só é
    marcado como enviado depois que a mensagem com botões saiu; se ela falhar,
    fica pendente para a próxima chamada.
    """
    filtro = Filtro(busca, centroides)
    res = ResultadoEnvio()
    pendentes = repo.alertas_pendentes(conn, limite)
    for n, alerta in enumerate(pendentes):
        if n:
            dormir(pausa_s)  # o Telegram limita ~1 mensagem/s por chat
        item = repo.ler_listing(conn, alerta["listing_id"])
        if item is None:
            repo.marcar_alerta_erro(conn, alerta["id"], "anúncio não encontrado")
            res.erros.append(f"alerta {alerta['id']}: anúncio não encontrado")
            continue
        cluster = alerta["cluster_id"]
        status = repo.status_atual(conn, cluster)
        try:
            tg.enviar_fotos(alertas.fotos(item))
        except TelegramErro as e:
            log.warning("alerta %s: fotos não enviadas (%s)", alerta["id"], e)
        try:
            msg = tg.enviar_texto(
                alertas.formatar(item, filtro.avaliar(item), status),
                alertas.teclado(cluster, status),
            )
        except TelegramErro as e:
            repo.marcar_alerta_erro(conn, alerta["id"], str(e))
            res.erros.append(f"alerta {alerta['id']}: {e}")
            if e.codigo in (401, 403, 404):  # token errado, bot bloqueado, chat errado
                break
            continue
        repo.marcar_alerta_enviado(conn, alerta["id"], msg["message_id"])
        res.enviados += 1
    res.restantes = len(repo.alertas_pendentes(conn, 10_000))
    return res


def processar_clique(
    conn: sqlite3.Connection,
    busca: BuscaConfig,
    centroides: Centroides,
    tg: Telegram,
    update: dict[str, Any],
) -> dict[str, Any]:
    """Recebe o update do Telegram (repassado pelo n8n), grava o evento e edita a mensagem."""
    cq = update.get("callback_query")
    if not cq:
        return {"ok": True, "ignorado": "sem callback_query"}
    mensagem = cq.get("message") or {}
    chat = str((mensagem.get("chat") or {}).get("id", ""))
    if chat != tg.chat_id:
        log.warning("clique de chat desconhecido ignorado")
        return {"ok": False, "ignorado": "chat desconhecido"}
    acao = alertas.interpretar_callback(cq.get("data", ""))
    if acao is None:
        tg.responder_clique(cq["id"], "Ação desconhecida")
        return {"ok": False, "ignorado": "callback desconhecido"}
    cluster, para = acao
    item = repo.listing_do_cluster(conn, cluster)
    if item is None:
        tg.responder_clique(cq["id"], "Imóvel não encontrado")
        return {"ok": False, "ignorado": "cluster sem anúncio"}

    mudou = repo.registrar_feedback(conn, cluster, para)
    texto = alertas.formatar(item, Filtro(busca, centroides).avaliar(item), para)
    if mensagem.get("message_id"):
        tg.editar_texto(mensagem["message_id"], texto, alertas.teclado(cluster, para))
    tg.responder_clique(cq["id"], f"Marcado: {alertas.ROTULO_STATUS[para]}")
    return {"ok": True, "cluster_id": cluster, "status": para, "evento": mudou}
