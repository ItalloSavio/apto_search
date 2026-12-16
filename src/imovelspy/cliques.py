"""Ouvinte dos cliques nos botões, por long polling (ADR 0006).

O n8n aceita só uma credencial de Telegram, e ela é do Job Hunter. Por isso o
`imovelspy serve` busca os cliques direto no Telegram (`getUpdates`), numa thread
de fundo, e entrega cada um a `envio.processar_clique`, o mesmo código que o
`POST /feedback` usa.

Clique feito com o serviço parado fica guardado no Telegram (até 24 h) e é
processado quando ele volta.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from imovelspy import envio
from imovelspy.config import carregar_busca
from imovelspy.pipeline.geo import carregar_centroides
from imovelspy.store.db import conectar, migrar
from imovelspy.telegram import Telegram, TelegramErro

log = logging.getLogger(__name__)

ESPERA_S = 25  # quanto o Telegram segura cada getUpdates esperando um clique
PAUSA_ERRO_S = (5, 10, 30, 60)  # espera crescente depois de falhas seguidas


class OuvinteCliques:
    def __init__(
        self,
        db: Path,
        config: Path | None,
        centroides: Path | str | None,
        telegram: Callable[[], Telegram],
        *,
        espera_s: int = ESPERA_S,
    ):
        self.db, self.config, self.centroides = db, config, centroides
        self.fabrica_tg = telegram
        self.espera_s = espera_s
        self.offset: int | None = None
        self.processados = 0
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None

    # --- ciclo de vida ------------------------------------------------------------

    def iniciar(self) -> None:
        self._thread = threading.Thread(target=self._laco, name="ouvinte-cliques", daemon=True)
        self._thread.start()

    def parar(self, timeout: float = 5) -> None:
        self._parar.set()
        if self._thread:
            self._thread.join(timeout)

    @property
    def vivo(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    # --- trabalho -----------------------------------------------------------------

    def rodada(self, tg: Telegram) -> int:
        """Um getUpdates e o processamento do que veio. Devolve quantos cliques tratou."""
        updates = tg.atualizacoes(self.offset, self.espera_s, ["callback_query"])
        tratados = 0
        for update in updates:
            # Avança o offset antes de processar: um clique que quebra o código não
            # pode travar a fila para sempre (ele fica registrado no log).
            self.offset = update["update_id"] + 1
            if "callback_query" not in update:
                continue
            try:
                self._processar(tg, update)
                tratados += 1
            except Exception:
                log.exception("clique %s não processado", update.get("update_id"))
        self.processados += tratados
        return tratados

    def _processar(self, tg: Telegram, update: dict[str, Any]) -> None:
        conn = conectar(self.db)
        try:
            migrar(conn)
            r = envio.processar_clique(
                conn, carregar_busca(self.config), carregar_centroides(self.centroides), tg, update
            )
            log.info("clique: %s", r)
        finally:
            conn.close()

    def _laco(self) -> None:
        tg = self.fabrica_tg()
        falhas = 0
        log.info("ouvinte de cliques ligado")
        while not self._parar.is_set():
            try:
                self.rodada(tg)
                falhas = 0
            except TelegramErro as e:
                if e.codigo == 401:
                    log.error("token do Telegram recusado; ouvinte de cliques desligado")
                    return
                if e.codigo == 409:
                    # Outro getUpdates rodando (dois `serve`) ou webhook registrado no bot.
                    log.error("telegram 409: outro ouvinte ou webhook ativo no bot")
                self._esperar_depois_de_falha(falhas, e)
                falhas += 1
            except Exception as e:  # bug ou banco travado: não pode matar a thread
                log.exception("ouvinte de cliques: erro inesperado")
                self._esperar_depois_de_falha(falhas, e)
                falhas += 1
        log.info("ouvinte de cliques desligado")

    def _esperar_depois_de_falha(self, falhas: int, erro: Exception) -> None:
        espera = PAUSA_ERRO_S[min(falhas, len(PAUSA_ERRO_S) - 1)]
        log.warning("ouvinte de cliques: %s; nova tentativa em %ss", erro, espera)
        self._parar.wait(espera)
