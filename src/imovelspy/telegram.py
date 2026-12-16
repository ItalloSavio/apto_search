"""Cliente mínimo da Bot API do Telegram (bot exclusivo do Apto Hunter).

O token vai na URL (`https://api.telegram.org/bot<TOKEN>/metodo`). Por isso
nenhuma exceção daqui carrega a URL ou a mensagem original da biblioteca HTTP:
só o nome do erro e a descrição que o Telegram devolveu.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)

API = "https://api.telegram.org"

Transporte = Callable[[str, dict[str, Any]], dict[str, Any]]


class TelegramNaoConfigurado(Exception):
    """Falta TELEGRAM_BOT_TOKEN ou TELEGRAM_CHAT_ID no .env."""


class TelegramErro(Exception):
    def __init__(self, metodo: str, codigo: int | None, descricao: str):
        self.metodo, self.codigo, self.descricao = metodo, codigo, descricao
        super().__init__(f"telegram {metodo}: {codigo} {descricao}")


def _transporte_http(token: str, timeout: float = 40) -> Transporte:
    from curl_cffi import requests as creq

    sessao = creq.Session()

    def enviar(metodo: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            resp = sessao.post(f"{API}/bot{token}/{metodo}", json=payload, timeout=timeout)
            return resp.json()
        except Exception as e:  # a mensagem original pode conter a URL com o token
            raise TelegramErro(metodo, None, f"falha de rede ({type(e).__name__})") from None

    return enviar


class Telegram:
    def __init__(
        self,
        token: str,
        chat_id: str | int,
        *,
        transporte: Transporte | None = None,
        dormir: Callable[[float], None] = time.sleep,
    ):
        self.chat_id = str(chat_id)
        self._enviar = transporte or _transporte_http(token)
        self._dormir = dormir

    @classmethod
    def do_env(cls, **kw: Any) -> Telegram:
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        if not token or not chat:
            raise TelegramNaoConfigurado(
                "preencha TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID no .env (ver docs/operacao.md)"
            )
        return cls(token, chat, **kw)

    def chamar(self, metodo: str, **payload: Any) -> Any:
        """Chama um método. Em 429 do Telegram espera `retry_after` e tenta uma vez mais."""
        for tentativa in (1, 2):
            resp = self._enviar(metodo, payload)
            if resp.get("ok"):
                return resp.get("result")
            codigo = resp.get("error_code")
            espera = (resp.get("parameters") or {}).get("retry_after")
            if codigo == 429 and espera and tentativa == 1:
                log.warning("telegram pediu para esperar %ss", espera)
                self._dormir(float(espera))
                continue
            raise TelegramErro(metodo, codigo, str(resp.get("description", "")))
        raise AssertionError("inalcançável")

    # --- atalhos ---------------------------------------------------------------

    def enviar_texto(self, texto: str, teclado: dict | None = None) -> dict:
        payload: dict[str, Any] = {
            "chat_id": self.chat_id,
            "text": texto,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }
        if teclado:
            payload["reply_markup"] = teclado
        return self.chamar("sendMessage", **payload)

    def enviar_fotos(self, urls: list[str]) -> None:
        """Uma foto: sendPhoto. Duas ou mais: álbum (sendMediaGroup, máx. 10)."""
        if not urls:
            return
        if len(urls) == 1:
            self.chamar("sendPhoto", chat_id=self.chat_id, photo=urls[0])
            return
        midia = [{"type": "photo", "media": u} for u in urls[:10]]
        self.chamar("sendMediaGroup", chat_id=self.chat_id, media=midia)

    def editar_texto(self, message_id: int, texto: str, teclado: dict | None = None) -> None:
        payload: dict[str, Any] = {
            "chat_id": self.chat_id,
            "message_id": message_id,
            "text": texto,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }
        if teclado:
            payload["reply_markup"] = teclado
        try:
            self.chamar("editMessageText", **payload)
        except TelegramErro as e:
            if "message is not modified" not in e.descricao:
                raise

    def responder_clique(self, callback_query_id: str, texto: str = "") -> None:
        self.chamar("answerCallbackQuery", callback_query_id=callback_query_id, text=texto)

    def atualizacoes(
        self, offset: int | None = None, espera_s: int = 0, tipos: list[str] | None = None
    ) -> list[dict]:
        """getUpdates (long polling): segura a conexão até `espera_s` esperando novidade.

        Passar `offset = último update_id + 1` confirma ao Telegram o que já foi lido.
        Só funciona se o bot não tiver webhook registrado.
        """
        payload: dict[str, Any] = {"timeout": espera_s}
        if offset is not None:
            payload["offset"] = offset
        if tipos is not None:
            payload["allowed_updates"] = tipos
        return self.chamar("getUpdates", **payload)
