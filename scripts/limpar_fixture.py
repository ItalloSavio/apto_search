"""Gera fixtures limpas (sem dado pessoal de anunciante) a partir das respostas
brutas da prova de acesso (scripts/_saida/).

Uso:
    uv run python scripts/limpar_fixture.py

Regra (CLAUDE.md, LGPD): fixture não guarda nome, telefone, e-mail ou CRECI de
anunciante. O script remove e, no fim, CONFERE: todo valor pessoal encontrado
na resposta bruta não pode aparecer na fixture. Se aparecer, falha.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "scripts" / "_saida"
FIXTURES = RAIZ / "tests" / "fixtures"

REMOVIDO = "[removido]"

# Chaves cujo valor é dado pessoal/de contato do anunciante, em qualquer nível.
CHAVES_PESSOAIS = {
    "phones",
    "advertiserContact",
    "whatsappNumber",
    "licenseNumber",  # CRECI
    "websiteUrl",
    "logoUrl",
    "email",
    "transactionalSellerName",
    "sellerName",
}
# Objetos cujo "name" é o nome do anunciante.
OBJETOS_COM_NOME_DE_ANUNCIANTE = {"account", "accountLink", "advertiser", "owner", "publisher"}

TELEFONE = re.compile(r"(?<!\d)\(?0?\d{2}\)?[\s.-]?9\d{4}[\s.-]?\d{4}(?!\d)")
CRECI = re.compile(r"creci[\s:./-]*(?:n[º°o.]?\s*)?[\d.\-/]+[a-z]?(?:[\s/-]*[a-z]{2}\b)?", re.IGNORECASE)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")

# Texto livre (descrição, título) pode trazer nome de corretor no bloco de contato,
# e nome próprio não se detecta com regex. Regra: cortar o texto no primeiro
# marcador de contato. Perde-se o fim da descrição, o que é aceitável numa fixture.
CHAVES_TEXTO_LIVRE = {"description", "subject", "title"}
MARCADORES_CONTATO = re.compile(
    r"corretor|creci|whats|zap\b|chama no|chame no|ligue|contato|fale com|telefone|tel[:.]"
    r"|imobili[aá]ria|e-?mail|interessou",
    re.IGNORECASE,
)


DESCRICAO_SUBSTITUTA = "[descrição removida da fixture: texto livre pode conter nome de anunciante]"
NOME_PROPRIO = re.compile(r"\b[A-ZÁÉÍÓÚÂÊÔÃÕ][a-záéíóúâêôãõç]+(?: [A-ZÁÉÍÓÚÂÊÔÃÕ][a-záéíóúâêôãõç]+)+")


def _trechos_suspeitos(texto: str) -> set[str]:
    """Nomes Capitalizados até 60 caracteres antes de um marcador de contato
    ("Fulana de Tal – Corretora"). Usados só para CONFERIR que sumiram."""
    suspeitos = set()
    for m in MARCADORES_CONTATO.finditer(texto):
        janela = texto[max(0, m.start() - 60) : m.start()]
        suspeitos.update(n for n in NOME_PROPRIO.findall(janela) if len(n) >= 8)
    return suspeitos


def cortar_contato(texto: str) -> str:
    m = MARCADORES_CONTATO.search(texto)
    return texto if not m else texto[: m.start()].rstrip() + f" {REMOVIDO}"


def _valores_texto(v) -> list[str]:
    if isinstance(v, str):
        return [v]
    if isinstance(v, list):
        return [s for x in v for s in _valores_texto(x)]
    if isinstance(v, dict):
        return [s for x in v.values() for s in _valores_texto(x)]
    return []


def limpar_obj(obj, achados: set[str], pai: str = ""):
    """Remove dado pessoal de um JSON, guardando em `achados` o que removeu."""
    if isinstance(obj, dict):
        novo = {}
        for k, v in obj.items():
            if k in CHAVES_PESSOAIS:
                achados.update(s for s in _valores_texto(v) if len(s) >= 4)
                novo[k] = REMOVIDO if isinstance(v, str) else None
            elif k == "name" and pai in OBJETOS_COM_NOME_DE_ANUNCIANTE and isinstance(v, str):
                if v:
                    achados.add(v)
                novo[k] = REMOVIDO
            elif k == "description" and isinstance(v, str) and v:
                # Descrição é texto longo e livre: o nome do corretor costuma vir
                # ANTES de qualquer marcador ("Fulana de Tal – Corretora"). Não há
                # regra segura, então a fixture não guarda descrição real.
                achados.update(_trechos_suspeitos(v))
                novo[k] = DESCRICAO_SUBSTITUTA
            elif k in CHAVES_TEXTO_LIVRE and isinstance(v, str):
                cortado = cortar_contato(v)
                if cortado != v:
                    achados.add(v[len(cortado) - len(REMOVIDO) - 1 :][:60])
                novo[k] = limpar_texto(cortado, achados)
            else:
                novo[k] = limpar_obj(v, achados, k)
        return novo
    if isinstance(obj, list):
        return [limpar_obj(x, achados, pai) for x in obj]
    if isinstance(obj, str):
        return limpar_texto(obj, achados)
    return obj


def limpar_texto(s: str, achados: set[str]) -> str:
    for rx in (TELEFONE, CRECI, EMAIL):
        for m in rx.findall(s):
            if "olx" in m.lower():  # e-mail institucional do portal, não do anunciante
                continue
            achados.add(m)
        s = rx.sub(lambda m: m.group(0) if "olx" in m.group(0).lower() else REMOVIDO, s)
    return s


def conferir(texto_final: str, achados: set[str], nome: str) -> None:
    vazou = sorted(a for a in achados if a and a != REMOVIDO and a in texto_final)
    if vazou:
        raise SystemExit(f"[{nome}] dado pessoal ainda presente na fixture: {vazou[:5]}")
    print(f"[{nome}] ok — {len(achados)} valores pessoais removidos e conferidos")


# ---------------------------------------------------------------- por portal


def fixture_glue(origem: str, destino: str, nome: str) -> None:
    bruto = json.loads((SAIDA / origem).read_text(encoding="utf-8"))
    achados: set[str] = set()
    limpo = limpar_obj(bruto, achados)
    texto = json.dumps(limpo, ensure_ascii=False, indent=1)
    conferir(texto, achados, nome)
    _gravar(destino, texto)


OLX_RSC = re.compile(r'(self\.__next_f\.push\(\[1,")(.*?)("\]\)</script>)', re.DOTALL)


def fixture_olx(origem: str, destino: str) -> None:
    html = (SAIDA / origem).read_text(encoding="utf-8")
    achados: set[str] = set()

    # 1) payload RSC: decodifica a string JS, limpa o JSON dos anúncios, recodifica.
    def _limpar_chunk(m: re.Match) -> str:
        raw = json.loads('"' + m.group(2) + '"')
        i = raw.find('"ads":')
        if i >= 0:
            j = i + len('"ads":')
            ads, fim = json.JSONDecoder().raw_decode(raw[j:])
            ads = limpar_obj(ads, achados)
            raw = raw[:j] + json.dumps(ads, ensure_ascii=False, separators=(",", ":")) + raw[j + fim :]
        for k in CHAVES_PESSOAIS:  # qualquer ocorrência fora de "ads"
            for v in re.findall(rf'"{k}":"([^"]*)"', raw):
                if v:
                    achados.add(v)
            raw = re.sub(rf'"{k}":"[^"]*"', f'"{k}":"{REMOVIDO}"', raw)
        recod = json.dumps(raw, ensure_ascii=False)[1:-1]
        return m.group(1) + recod + m.group(3)

    html = OLX_RSC.sub(_limpar_chunk, html)
    # 2) HTML visível: telefones/CRECI/e-mail em títulos e textos.
    html = limpar_texto(html, achados)
    conferir(html, achados, "olx")
    _gravar(destino, html)


def fixture_quintoandar(origem: str, destino: str) -> None:
    """QuintoAndar não atende Fortaleza: guardamos só o trecho do estado que prova isso."""
    html = (SAIDA / origem).read_text(encoding="utf-8")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.DOTALL)
    estado = json.loads(m.group(1))["props"]["pageProps"]["initialState"]
    recorte = {
        "_nota": "Recorte do __NEXT_DATA__ da busca de compra em Fortaleza (15/12/2026). "
        "A busca do servidor volta vazia e Fortaleza não está em supportedCities.",
        "route": estado["route"],
        "search": {
            "visibleHouses": estado["search"]["visibleHouses"],
            "markers": estado["search"]["markers"],
            "region": estado["search"]["region"],
        },
        "alertRegion": {"isInSupportedCity": estado["alertRegion"]["isInSupportedCity"]},
        "supportedCities": sorted(c["slug"] for c in estado["supportedCities"]),
    }
    achados: set[str] = set()
    limpo = limpar_obj(recorte, achados)
    texto = json.dumps(limpo, ensure_ascii=False, indent=1)
    conferir(texto, achados, "quintoandar")
    _gravar(destino, texto)


def _gravar(destino: str, texto: str) -> None:
    caminho = FIXTURES / destino
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(texto, encoding="utf-8")
    print(f"   -> {caminho.relative_to(RAIZ)} ({len(texto) // 1024} KB)")


def main() -> int:
    # Só regenera o portal que tem resposta crua em scripts/_saida/; os outros ficam.
    tarefas = [
        ("zap_api__curl_cffi.json",
         lambda o: fixture_glue(o, "zap/busca_fortaleza.json", "zap")),
        ("vivareal_api__curl_cffi.json",
         lambda o: fixture_glue(o, "vivareal/busca_fortaleza.json", "vivareal")),
        ("olx_pagina__curl_cffi.html",
         lambda o: fixture_olx(o, "olx/busca_fortaleza.html")),
        ("quintoandar_pagina__curl_cffi.html",
         lambda o: fixture_quintoandar(o, "quintoandar/busca_fortaleza_sem_resultados.json")),
    ]
    feitas = 0
    for origem, gerar in tarefas:
        if (SAIDA / origem).exists():
            gerar(origem)
            feitas += 1
        else:
            print(f"   (pulado: scripts/_saida/{origem} não existe)")
    return 0 if feitas else 1


if __name__ == "__main__":
    sys.exit(main())
