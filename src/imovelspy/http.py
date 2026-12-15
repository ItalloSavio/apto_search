"""Sessão HTTP educada, uma por portal.

Regras (CLAUDE.md, valores em config/busca.yaml > coleta):
- TLS de Chrome via curl_cffi (`impersonate="chrome"`): os portais barram o TLS do requests.
- Pausa aleatória entre páginas do mesmo portal (a primeira requisição não espera).
- Teto diário de requisições por portal, fora da carga inicial.
- Retry com backoff só para erro de rede (timeout, conexão, DNS).
- 403, 429 ou captcha: levanta `PortalBloqueou` na hora. Nunca retry.
"""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable
from typing import Any

from curl_cffi import requests as creq
from curl_cffi.requests.exceptions import ConnectionError as CurlConnectionError
from curl_cffi.requests.exceptions import Timeout as CurlTimeout

from imovelspy.models import Coleta

log = logging.getLogger(__name__)

# Marcadores vistos nas páginas de bloqueio (Fase 0: 403 do Cloudflare trazia
# "captcha", "challenge-platform" e "Attention Required"). As respostas normais
# de ZAP e OLX não têm nenhum deles.
MARCADORES_CAPTCHA = (
    "captcha",
    "challenge-platform",
    "attention required",
    "cf-chl",
    "px-captcha",
    "_incapsula_",
)

ERROS_DE_REDE = (CurlConnectionError, CurlTimeout)


class PortalBloqueou(Exception):
    """O portal respondeu 403, 429 ou captcha. Suspende o portal; não tente de novo."""

    def __init__(self, portal: str, motivo: str, url: str):
        self.portal = portal
        self.motivo = motivo  # "403", "429" ou "captcha"
        self.url = url
        super().__init__(f"{portal} bloqueou ({motivo}) em {url}")


class TetoDiarioAtingido(Exception):
    """O portal já recebeu o máximo de requisições do dia."""


def detectar_bloqueio(status: int, corpo: str) -> str | None:
    """Devolve o motivo do bloqueio ("403", "429", "captcha") ou None."""
    if status in (403, 429):
        return str(status)
    trecho = corpo[:200_000].lower()
    if any(m in trecho for m in MARCADORES_CAPTCHA):
        return "captcha"
    return None


class SessaoPortal:
    """Sessão curl_cffi para um portal, com pausas, teto e freio de emergência.

    `requisicoes_hoje` vem do banco (repo.requisicoes_hoje) para o teto valer entre
    rodadas. Em `carga_inicial` o teto diário não se aplica.
    """

    def __init__(
        self,
        portal: str,
        coleta: Coleta,
        *,
        requisicoes_hoje: int = 0,
        carga_inicial: bool = False,
        dormir: Callable[[float], None] = time.sleep,
        sessao: Any | None = None,
    ):
        self.portal = portal
        self.coleta = coleta
        self.requisicoes_hoje = requisicoes_hoje
        self.carga_inicial = carga_inicial
        self.requisicoes = 0  # feitas por esta sessão (inclui retries)
        self.ultima_resposta: str | None = None  # texto da última resposta boa
        self._dormir = dormir
        self._sessao = sessao or creq.Session(impersonate="chrome")

    def _pausar_entre_paginas(self) -> None:
        if self.requisicoes == 0:
            return
        minimo, maximo = self.coleta.pausa_entre_paginas_s
        self._dormir(random.uniform(minimo, maximo))

    def _checar_teto(self) -> None:
        if self.carga_inicial:
            return
        if self.requisicoes_hoje >= self.coleta.requisicoes_por_dia_max:
            raise TetoDiarioAtingido(
                f"{self.portal}: teto de {self.coleta.requisicoes_por_dia_max} "
                "requisições/dia atingido"
            )

    def get(self, url: str, **kwargs: Any) -> Any:
        """GET com as regras acima. Devolve a resposta curl_cffi com status 2xx/3xx."""
        self._pausar_entre_paginas()
        tentativas = self.coleta.retries_rede + 1
        for tentativa in range(1, tentativas + 1):
            self._checar_teto()
            self.requisicoes += 1
            if not self.carga_inicial:
                self.requisicoes_hoje += 1
            try:
                resp = self._sessao.get(url, timeout=self.coleta.timeout_s, **kwargs)
            except ERROS_DE_REDE as e:
                if tentativa == tentativas:
                    raise
                espera = 2**tentativa
                log.warning("%s: erro de rede (%s), nova tentativa em %ss",
                            self.portal, type(e).__name__, espera)
                self._dormir(espera)
                continue
            motivo = detectar_bloqueio(resp.status_code, resp.text)
            if motivo:
                raise PortalBloqueou(self.portal, motivo, url)
            resp.raise_for_status()
            self.ultima_resposta = resp.text
            return resp
        raise AssertionError("inalcançável")

    def close(self) -> None:
        close = getattr(self._sessao, "close", None)
        if close:
            close()

    def __enter__(self) -> SessaoPortal:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def pausa_entre_portais(coleta: Coleta, dormir: Callable[[float], None] = time.sleep) -> float:
    minimo, maximo = coleta.pausa_entre_portais_s
    segundos = random.uniform(minimo, maximo)
    dormir(segundos)
    return segundos
