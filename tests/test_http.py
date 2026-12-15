"""Regras da sessão HTTP, com uma sessão falsa (nenhuma requisição real)."""

import pytest
from curl_cffi.requests.exceptions import ConnectionError as CurlConnectionError

from imovelspy.http import PortalBloqueou, SessaoPortal, TetoDiarioAtingido, detectar_bloqueio
from tests.conftest import RAIZ


class Resp:
    def __init__(self, status=200, text="{}"):
        self.status_code = status
        self.text = text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class SessaoFalsa:
    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.chamadas = 0

    def get(self, url, **kw):
        self.chamadas += 1
        r = self.respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def _sessao(busca, respostas, **kw):
    pausas = []
    falsa = SessaoFalsa(respostas)
    s = SessaoPortal("zap", busca.coleta, dormir=pausas.append, sessao=falsa, **kw)
    return s, falsa, pausas


@pytest.mark.parametrize("status", [403, 429])
def test_403_e_429_bloqueiam_sem_retry(busca, status):
    s, falsa, _ = _sessao(busca, [Resp(status)])
    with pytest.raises(PortalBloqueou) as e:
        s.get("https://x")
    assert e.value.motivo == str(status)
    assert falsa.chamadas == 1


def test_captcha_com_status_200_bloqueia(busca):
    s, falsa, _ = _sessao(busca, [Resp(200, "<html>Please solve the CAPTCHA</html>")])
    with pytest.raises(PortalBloqueou, match="captcha"):
        s.get("https://x")
    assert falsa.chamadas == 1


def test_fixtures_reais_nao_parecem_captcha():
    for f in ["zap/busca_fortaleza.json", "olx/busca_fortaleza.html"]:
        texto = (RAIZ / "tests" / "fixtures" / f).read_text(encoding="utf-8")
        assert detectar_bloqueio(200, texto) is None, f


def test_erro_de_rede_tem_retry_com_backoff(busca):
    s, falsa, pausas = _sessao(busca, [CurlConnectionError("caiu"), Resp(200)])
    assert s.get("https://x").status_code == 200
    assert falsa.chamadas == 2
    assert pausas == [2]  # backoff, sem pausa de página na 1ª requisição


def test_erro_de_rede_desiste_depois_dos_retries(busca):
    n = busca.coleta.retries_rede + 1
    s, falsa, _ = _sessao(busca, [CurlConnectionError("caiu")] * n)
    with pytest.raises(CurlConnectionError):
        s.get("https://x")
    assert falsa.chamadas == n


def test_pausa_entre_paginas_dentro_do_intervalo(busca):
    s, _, pausas = _sessao(busca, [Resp(), Resp(), Resp()])
    for _ in range(3):
        s.get("https://x")
    minimo, maximo = busca.coleta.pausa_entre_paginas_s
    assert len(pausas) == 2
    assert all(minimo <= p <= maximo for p in pausas)


def test_teto_diario(busca):
    teto = busca.coleta.requisicoes_por_dia_max
    s, falsa, _ = _sessao(busca, [Resp(), Resp()], requisicoes_hoje=teto - 1)
    s.get("https://x")
    with pytest.raises(TetoDiarioAtingido):
        s.get("https://x")
    assert falsa.chamadas == 1


def test_carga_inicial_ignora_teto(busca):
    teto = busca.coleta.requisicoes_por_dia_max
    s, _, _ = _sessao(busca, [Resp()], requisicoes_hoje=teto, carga_inicial=True)
    assert s.get("https://x").status_code == 200
