"""Gera config/bairros.yaml com o centroide de cada bairro principal.

Fonte: Nominatim (OpenStreetMap). Uma consulta por bairro, 1,1 s entre elas
(política de uso do Nominatim: no máximo 1 por segundo, User-Agent identificado).
As respostas ficam em cache em scripts/_saida/nominatim/; rodar de novo não
consulta o que já está em cache.

Uso:
    uv run python scripts/gerar_bairros.py
"""

from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from imovelspy.config import carregar_busca  # noqa: E402
from imovelspy.texto import normalizar  # noqa: E402

CACHE = RAIZ / "scripts" / "_saida" / "nominatim"
DESTINO = RAIZ / "config" / "bairros.yaml"
URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "apto-hunter/0.1 (uso pessoal, consulta unica de centroides)"


def consultar(bairro: str, cidade: str, estado: str) -> list[dict]:
    arq = CACHE / f"{normalizar(bairro).replace(' ', '_')}.json"
    if arq.exists():
        return json.loads(arq.read_text(encoding="utf-8"))
    params = {
        "q": f"{bairro}, {cidade}, {estado}, Brasil",
        "format": "jsonv2",
        "addressdetails": "1",
        "limit": "5",
    }
    req = urllib.request.Request(
        f"{URL}?{urllib.parse.urlencode(params)}", headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        dados = json.loads(resp.read().decode("utf-8"))
    CACHE.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    time.sleep(1.1)
    return dados


def escolher(resultados: list[dict], cidade: str) -> dict | None:
    """Prefere o limite administrativo do bairro (boundary), dentro da cidade certa."""
    def na_cidade(r: dict) -> bool:
        end = r.get("address", {})
        alvo = normalizar(cidade)
        if normalizar(end.get("city") or end.get("town") or "") == alvo:
            return True
        # Alguns bairros (ex.: Montese) vêm sem "city"; a cidade está no display_name.
        partes = [normalizar(p) for p in (r.get("display_name") or "").split(",")]
        return alvo in partes

    candidatos = [r for r in resultados if na_cidade(r)]
    for preferido in (
        lambda r: r.get("category") == "boundary" or r.get("class") == "boundary",
        lambda r: r.get("addresstype") in ("suburb", "neighbourhood", "quarter"),
        lambda r: True,
    ):
        for r in candidatos:
            if preferido(r):
                return r
    return None


def main() -> int:
    busca = carregar_busca(RAIZ / "config" / "busca.yaml")
    cidade, estado = busca.cidade.nome, busca.cidade.estado
    saida, faltando = {}, []
    for bairro in busca.bairros.principais:
        r = escolher(consultar(bairro, cidade, estado), cidade)
        if r is None:
            faltando.append(bairro)
            continue
        saida[bairro] = {
            "lat": round(float(r["lat"]), 6),
            "lon": round(float(r["lon"]), 6),
            "osm": f"{r.get('osm_type')}/{r.get('osm_id')}",
            "tipo": r.get("addresstype") or r.get("type"),
        }
        print(f"{bairro:16} {saida[bairro]}")
    if faltando:
        print(f"SEM RESULTADO: {faltando}. Preencha à mão e registre a fonte.", file=sys.stderr)
        return 1
    cabecalho = (
        "# Centroide de cada bairro principal (usado no raio de arredores).\n"
        "# Gerado por scripts/gerar_bairros.py a partir do Nominatim (OpenStreetMap),\n"
        f"# em {date.today():%d/%m/%Y}. Dados © contribuidores do OpenStreetMap, licença ODbL.\n"
        "# Ver docs/decisoes/0004-centroides-dos-bairros.md.\n"
    )
    DESTINO.write_text(
        cabecalho + yaml.safe_dump({"bairros": saida}, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    print(f"-> {DESTINO.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
