"""Do anúncio novo à mensagem do Telegram.

- `enfileirar_novos`: anúncio novo + passou no filtro -> alerta pendente.
- `backfill`: o mesmo para os anúncios ativos que nunca foram alertados.
- `formatar` / `teclado`: texto (HTML do Telegram) e botões do alerta.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape

from imovelspy.models import BuscaConfig, Listing
from imovelspy.pipeline.filters import Filtro, Resultado
from imovelspy.pipeline.geo import Centroides
from imovelspy.store import repo

PORTAIS = {"zap": "ZAP", "olx": "OLX"}
MAX_FOTOS = 4

# Ações que os botões aceitam nesta fase (plano/02: o resto vem na Fase 7).
ACOES = {
    "interessa": ("⭐ Interessa", "✅ Interessa"),
    "descartado": ("👎 Descartar", "✅ Descartado"),
}
ROTULO_STATUS = {
    "novo": "🆕 Novo",
    "interessa": "⭐ Interessa",
    "descartado": "👎 Descartado",
}


@dataclass
class Enfileirados:
    avaliados: int = 0
    passaram: int = 0
    enfileirados: int = 0


def enfileirar(
    conn: sqlite3.Connection, filtro: Filtro, listings: Iterable[Listing]
) -> Enfileirados:
    """Filtra e põe na fila. O índice único de `alerts` garante um alerta por imóvel."""
    res = Enfileirados()
    for item in listings:
        res.avaliados += 1
        if not filtro.avaliar(item).passou:
            continue
        res.passaram += 1
        cluster = repo.garantir_cluster(conn, item.id)
        if repo.enfileirar_alerta(conn, cluster, item.id):
            res.enfileirados += 1
    return res


def enfileirar_novos(
    conn: sqlite3.Connection, busca: BuscaConfig, centroides: Centroides, ids: Iterable[str]
) -> Enfileirados:
    itens = [i for i in (repo.ler_listing(conn, id_) for id_ in ids) if i is not None]
    return enfileirar(conn, Filtro(busca, centroides), itens)


def backfill(conn: sqlite3.Connection, busca: BuscaConfig, centroides: Centroides) -> Enfileirados:
    """Anúncios ativos que passam no filtro e nunca tiveram alerta entram na fila."""
    return enfileirar(conn, Filtro(busca, centroides), repo.listings_ativos(conn))


# --- formatação ----------------------------------------------------------------


def _reais(v: float) -> str:
    return "R$ " + f"{v:,.0f}".replace(",", ".")


def _numero(v: float) -> str:
    return f"{v:,.1f}".rstrip("0").rstrip(".").replace(",", "X").replace(".", ",").replace("X", ".")


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _tempo_no_mercado(publicado: datetime | None, agora: datetime) -> str | None:
    if publicado is None:
        return None
    dias = (agora - publicado).days
    if dias <= 0:
        return "publicado hoje"
    return f"no mercado há {_plural(dias, 'dia', 'dias')}"


def formatar(
    item: Listing,
    resultado: Resultado,
    status: str | None = None,
    agora: datetime | None = None,
) -> str:
    """Mensagem do alerta (parse_mode HTML). Sem nota nem riscos (Fases 5 e 6)."""
    agora = agora or datetime.now(UTC)
    bairro = item.bairro or "bairro não informado"

    cab = []
    if item.quartos is not None:
        cab.append(f"{item.quartos}q")
    if item.area_m2:
        cab.append(f"{_numero(item.area_m2)} m²")
    cab.append(bairro)
    linha1 = f"🏠 <b>Apto {escape(' · '.join(cab))}</b>"

    preco = f"<b>{_reais(item.preco)}</b>" if item.preco else "preço não informado"
    if item.preco and item.area_m2:
        preco += f"  ({_reais(item.preco / item.area_m2)}/m²)"

    custos = []
    if item.condominio:
        custos.append(f"Condomínio {_reais(item.condominio)}")
    if item.iptu:
        custos.append(f"IPTU {_reais(item.iptu)}/mês")
    if item.banheiros is not None:
        custos.append(_plural(item.banheiros, "banheiro", "banheiros"))
    if item.vagas is not None:
        custos.append(_plural(item.vagas, "vaga", "vagas"))
    custos.append(
        {True: "com elevador", False: "sem elevador"}.get(item.elevador, "elevador não informado")
    )

    origem = [f"Portais: {PORTAIS.get(item.portal, item.portal)}"]
    tempo = _tempo_no_mercado(item.publicado_em, agora)
    if tempo:
        origem.append(tempo)

    linhas = [linha1, preco, escape(" · ".join(custos)), " · ".join(origem)]
    if resultado.via == "raio" and resultado.bairro_alvo:
        dist = _numero(resultado.distancia_km or 0)
        linhas.append(
            f"📍 {escape(bairro)}, a {dist} km do centro de {escape(resultado.bairro_alvo)}"
        )
    elif resultado.via == "arredor_nome":
        linhas.append(f"📍 {escape(bairro)} (arredores, sem coordenada)")
    if resultado.faltando:
        linhas.append(f"⚠️ Dado faltando: {escape(', '.join(resultado.faltando))}")
    nome_portal = PORTAIS.get(item.portal, item.portal)
    linhas.append(f'\n<a href="{escape(item.url, quote=True)}">Abrir no {nome_portal}</a>')
    if status and status != "novo":
        linhas.append(f"\n<b>Status:</b> {ROTULO_STATUS.get(status, status)}")
    return "\n".join(linhas)


def callback(cluster_id: int, acao: str) -> str:
    dado = f"fb:{cluster_id}:{acao}"
    assert len(dado.encode()) <= 64, "callback_data do Telegram tem no máximo 64 bytes"
    return dado


def teclado(cluster_id: int, status: str | None = None) -> dict:
    """inline_keyboard do alerta; o botão do status atual aparece marcado."""
    botoes = [
        {"text": ativo if status == acao else normal, "callback_data": callback(cluster_id, acao)}
        for acao, (normal, ativo) in ACOES.items()
    ]
    return {"inline_keyboard": [botoes]}


def fotos(item: Listing) -> list[str]:
    return item.fotos[:MAX_FOTOS]


def interpretar_callback(dado: str) -> tuple[int, str] | None:
    """'fb:12:interessa' -> (12, 'interessa'); None se não for um callback nosso."""
    partes = (dado or "").split(":")
    if len(partes) < 3 or partes[0] != "fb" or not partes[1].isdigit():
        return None
    if partes[2] not in ACOES:
        return None
    return int(partes[1]), partes[2]
