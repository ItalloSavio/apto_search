# 0004 — Centroides dos bairros

- **Data:** 16/12/2026
- **Status:** aceita
- **Arquivo:** `config/bairros.yaml`, gerado por `scripts/gerar_bairros.py`

## Contexto

O filtro aceita um anúncio que está a até 1,5 km do centro de algum bairro principal (`plano/00`). Para isso é preciso uma coordenada por bairro.

## Decisão

- **Fonte:** Nominatim, o geocodificador do OpenStreetMap. Uma consulta por bairro (`"<bairro>, Fortaleza, Ceará, Brasil"`), com 1,1 s entre elas e User-Agent identificado, como pede a política de uso do serviço. As respostas ficam em cache em `scripts/_saida/nominatim/`, fora do git.
- **Escolha do resultado:** primeiro o limite administrativo do bairro (`boundary`, `addresstype=suburb`) dentro de Fortaleza. Os 10 bairros principais saíram como relações administrativas do OSM (`relation/5522xxx`). O ponto devolvido é o centro de referência que o OSM usa para o bairro.
- **Resultado versionado** em `config/bairros.yaml`, com o id OSM de cada bairro para conferência. Licença dos dados: ODbL, © contribuidores do OpenStreetMap.

## Consequências

- O raio é medido em linha reta (haversine) a partir desse ponto, e não da borda do bairro. Um bairro grande "alcança" menos que o tamanho dele.
- A coordenada do anúncio vem do portal e pode estar errada. Na primeira análise, um anúncio da Barra do Ceará apareceu a 0,8 km de Farias Brito. Como o nome do bairro principal vale por si, o erro só afeta anúncios de bairros vizinhos.
- Para acrescentar um bairro principal: inclua-o em `busca.yaml` e rode `uv run python scripts/gerar_bairros.py`.
