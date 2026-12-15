# /// script
# requires-python = ">=3.11"
# dependencies = ["curl_cffi>=0.7", "requests>=2.31"]
# ///
"""Fase 0 — Prova de acesso.

Script isolado (não depende do pacote imovelspy). Faz UMA requisição de busca
por alvo, com pausa de 5 s entre elas, e registra o que voltou: status, tempo,
formato, quantidade de anúncios e quais campos existem.

Uso:
    uv run scripts/prova_acesso.py

As respostas brutas vão para scripts/_saida/ (fora do git). As fixtures limpas
são geradas depois, por scripts/limpar_fixture.py.
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

import requests
from curl_cffi import requests as creq

SAIDA = Path(__file__).parent / "_saida"
PAUSA_S = 5

PRECO_MAX = 500_000
QUARTOS_MIN = 2

# ---------------------------------------------------------------- alvos

ZAP_PARAMS = {
    "business": "SALE",
    "listingType": "USED",
    "unitTypes": "APARTMENT",
    "unitSubTypes": "UnitSubType_NONE,DUPLEX,TRIPLEX",
    "unitTypesV3": "APARTMENT",
    "usageTypes": "RESIDENTIAL",
    "addressCountry": "Brasil",
    "addressState": "Ceará",
    "addressCity": "Fortaleza",
    "addressLocationId": "BR>Ceara>NULL>Fortaleza",
    "addressPointLat": "-3.731862",
    "addressPointLon": "-38.526670",
    "levels": "CITY",
    "priceMax": str(PRECO_MAX),
    "bedrooms": "2,3,4",
    "sort": "MOST_RECENT",
    "categoryPage": "RESULT",
    "size": "30",
    "from": "0",
}


def alvo_glue(portal: str, dominio: str) -> dict:
    params = {**ZAP_PARAMS, "portal": portal}
    return {
        "url": "https://glue-api.zapimoveis.com.br/v2/listings?" + urlencode(params),
        "headers": {
            "x-domain": f".{dominio}",
            "origin": f"https://www.{dominio}",
            "referer": f"https://www.{dominio}/",
            "accept": "application/json",
        },
    }


ALVOS: list[dict] = [
    {
        "nome": "zap_pagina",
        "portal": "zap",
        "url": "https://www.zapimoveis.com.br/venda/apartamentos/ce+fortaleza/2-quartos/"
        f"?transacao=venda&tipos=apartamento_residencial&precoMaximo={PRECO_MAX}"
        "&quartos=2,3,4&ordem=MOST_RECENT",
        "headers": {},
    },
    {"nome": "zap_api", "portal": "zap", **alvo_glue("ZAP", "zapimoveis.com.br")},
    {
        "nome": "vivareal_pagina",
        "portal": "vivareal",
        "url": "https://www.vivareal.com.br/venda/ceara/fortaleza/apartamento_residencial/"
        f"?transacao=venda&precoMaximo={PRECO_MAX}&quartos=2,3,4&ordem=MOST_RECENT",
        "headers": {},
    },
    {"nome": "vivareal_api", "portal": "vivareal", **alvo_glue("VIVAREAL", "vivareal.com.br")},
    {
        "nome": "olx_pagina",
        "portal": "olx",
        "url": "https://www.olx.com.br/imoveis/venda/apartamentos/estado-ce/fortaleza-e-regiao/fortaleza"
        f"?pe={PRECO_MAX}&ros={QUARTOS_MIN}&sf=1",
        "headers": {},
    },
    {
        "nome": "quintoandar_pagina",
        "portal": "quintoandar",
        "url": "https://www.quintoandar.com.br/comprar/imovel/fortaleza-ce-brasil/apartamento"
        f"/de-0-a-{PRECO_MAX}-venda/{QUARTOS_MIN}-quartos",
        "headers": {},
    },
]

# Para comparar fingerprint TLS: só as páginas HTML, com requests puro.
ALVOS_REQUESTS = [a for a in ALVOS if a["nome"].endswith("_pagina")]

UA_CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# ---------------------------------------------------------------- análise

CAMPOS_INTERESSE = {
    "preco": ["price", "preco", "pricinginfos", "priceValue"],
    "condominio": ["monthlycondofee", "condominio", "condo"],
    "iptu": ["yearlyiptu", "iptu"],
    "area": ["usableareas", "area", "totalareas", "size"],
    "quartos": ["bedrooms", "rooms", "quartos"],
    "banheiros": ["bathrooms", "banheiros"],
    "vagas": ["parkingspaces", "garage_spaces", "parking", "vagas"],
    "elevador": ["elevator", "elevador", "amenities"],
    "bairro": ["neighborhood", "bairro"],
    "lat_lon": ["lat", "latitude", "lon", "lng", "longitude", "point"],
    "descricao": ["description", "descricao"],
    "fotos": ["medias", "images", "photos", "fotos"],
    "anunciante_tipo": ["publishertype", "advertisertype", "professionalad", "account", "seller"],
    "data_publicacao": ["createdat", "publishedat", "date", "publicationdate", "listtime"],
}


def chaves_recursivas(obj, prefixo="", acc=None, prof=0):
    acc = acc if acc is not None else set()
    if prof > 8:
        return acc
    if isinstance(obj, dict):
        for k, v in obj.items():
            acc.add(k.lower())
            chaves_recursivas(v, f"{prefixo}.{k}", acc, prof + 1)
    elif isinstance(obj, list):
        for v in obj[:3]:
            chaves_recursivas(v, prefixo, acc, prof + 1)
    return acc


def campos_presentes(chaves: set[str]) -> dict[str, bool]:
    return {
        campo: any(any(c in k for k in chaves) for c in candidatos)
        for campo, candidatos in CAMPOS_INTERESSE.items()
    }


def maior_lista_de_dicts(obj, caminho="$", melhor=None):
    """Acha a maior lista de objetos no JSON (heurística para 'a lista de anúncios')."""
    melhor = melhor or ("", [])
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj) and len(obj) > len(melhor[1]):
            melhor = (caminho, obj)
        for i, v in enumerate(obj[:50]):
            melhor = maior_lista_de_dicts(v, f"{caminho}[{i}]", melhor)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            melhor = maior_lista_de_dicts(v, f"{caminho}.{k}", melhor)
    return melhor


def analisar(nome: str, texto: str, content_type: str) -> dict:
    r: dict = {"bytes": len(texto)}
    dados = None
    if "json" in content_type or texto.lstrip().startswith("{"):
        r["formato"] = "JSON API"
        try:
            dados = json.loads(texto)
        except ValueError:
            r["formato"] = "JSON inválido"
    else:
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', texto, re.DOTALL)
        r["tem_next_data"] = bool(m)
        r["tem_ld_json"] = 'type="application/ld+json"' in texto
        r["tem_next_f_push"] = "self.__next_f.push" in texto  # Next.js App Router (RSC)
        r["parece_captcha"] = bool(
            re.search(
                r"captcha|cf-challenge|challenge-platform|Access Denied|px-captcha", texto, re.IGNORECASE
            )
        )
        if m:
            r["formato"] = "__NEXT_DATA__"
            try:
                dados = json.loads(m.group(1))
            except ValueError:
                r["formato"] = "__NEXT_DATA__ inválido"
        else:
            r["formato"] = "HTML"
            r["links_de_anuncio"] = len(
                set(re.findall(r'href="(https?://[^"]+?/(?:imovel|imoveis)/[^"]+)"', texto))
            )
    if dados is not None:
        caminho, lista = maior_lista_de_dicts(dados)
        r["caminho_lista"] = caminho
        r["n_itens"] = len(lista)
        chaves = chaves_recursivas(lista)
        r["campos"] = campos_presentes(chaves)
        r["chaves_amostra"] = sorted(chaves)[:200]
    return r


# ---------------------------------------------------------------- execução


def chamar(cliente: str, alvo: dict) -> dict:
    inicio = time.monotonic()
    try:
        if cliente == "curl_cffi":
            resp = creq.get(alvo["url"], headers=alvo["headers"], impersonate="chrome", timeout=30)
        else:
            headers = {"user-agent": UA_CHROME, **alvo["headers"]}
            resp = requests.get(alvo["url"], headers=headers, timeout=30)
    except Exception as e:  # noqa: BLE001 — queremos registrar qualquer falha de rede
        return {"erro": f"{type(e).__name__}: {e}", "tempo_s": round(time.monotonic() - inicio, 2)}

    texto = resp.text
    ct = resp.headers.get("content-type", "")
    ext = "json" if "json" in ct else "html"
    arquivo = SAIDA / f"{alvo['nome']}__{cliente}.{ext}"
    arquivo.write_text(texto, encoding="utf-8")
    return {
        "status": resp.status_code,
        "tempo_s": round(time.monotonic() - inicio, 2),
        "content_type": ct,
        "arquivo": arquivo.name,
        **analisar(alvo["nome"], texto, ct),
    }


def main() -> int:
    SAIDA.mkdir(exist_ok=True)
    rodadas = [("curl_cffi", a) for a in ALVOS] + [("requests", a) for a in ALVOS_REQUESTS]
    resultados = []
    for i, (cliente, alvo) in enumerate(rodadas):
        if i:
            time.sleep(PAUSA_S)
        print(f"-> {alvo['nome']} ({cliente}) ...", flush=True)
        res = {
            "alvo": alvo["nome"],
            "portal": alvo["portal"],
            "cliente": cliente,
            "url": alvo["url"],
            **chamar(cliente, alvo),
        }
        resumo = {k: res.get(k) for k in ("status", "tempo_s", "formato", "n_itens", "erro")}
        print(f"   {resumo}", flush=True)
        resultados.append(res)

    (SAIDA / "resultados.json").write_text(
        json.dumps(resultados, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nResultados completos em {SAIDA / 'resultados.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
