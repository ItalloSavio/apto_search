# 0001 — Prova de acesso aos portais

- **Data:** 15/12/2026
- **Status:** aceita em parte. A saída do QuintoAndar e o tratamento do VivaReal dependem de decisão do usuário (ver "Decisões pendentes").
- **Script:** `scripts/prova_acesso.py` (respostas brutas em `scripts/_saida/`, fora do git)

## Contexto

Antes de escrever qualquer coletor, era preciso saber, do PC do usuário (IP residencial em Fortaleza), quais portais respondem, em que formato e com quais campos. Havia três dúvidas abertas no plano:

1. O ZAP exige headers ou IP especiais?
2. A OLX ainda tem `__NEXT_DATA__`?
3. O QuintoAndar expõe os anúncios no `__NEXT_DATA__` ou só por XHR?

Busca usada: compra, apartamento, Fortaleza, até R$ 500.000, 2+ quartos, mais recentes primeiro. Uma requisição por alvo, com 5 s de pausa entre elas. No total foram 10 requisições: 6 com `curl_cffi` (impersonate Chrome) e 4 repetindo as páginas com `requests` puro, para comparar.

## Resultados

| Portal | Alvo | `curl_cffi` | `requests` puro | Formato | Anúncios na resposta |
| --- | --- | --- | --- | --- | --- |
| ZAP | `glue-api.zapimoveis.com.br/v2/listings` | 200, 0,9 s | não testado (API) | JSON API | 24 (total da busca: 5.531) |
| ZAP | página de busca | 200, 1,1 s | **403** | HTML (sem `__NEXT_DATA__`) | não analisado: a API basta |
| VivaReal | mesma glue-api, `portal=VIVAREAL` | 200, 0,9 s | não testado (API) | JSON API | 24, **os mesmos IDs do ZAP** |
| VivaReal | página de busca | 200, 0,9 s | **403** | HTML | não analisado |
| OLX | página de busca | 200, 1,1 s | **403** | **HTML com payload RSC do Next.js** (`self.__next_f.push`); **não tem `__NEXT_DATA__`** | 57 itens no JSON `ads` (50 anúncios e 7 blocos de publicidade sem preço) |
| QuintoAndar | `/comprar/imovel/fortaleza-ce-brasil/...` | 200, 1,0 s | 200 | `__NEXT_DATA__` | **0: o QuintoAndar não atende Fortaleza** |

### Campos disponíveis na busca

Formato: preenchidos/total da amostra.

| Campo | ZAP / VivaReal (glue-api) | OLX (`ads` no RSC) |
| --- | --- | --- |
| id | `listing.id` | `listId` |
| url | `link.href` (relativo; o formato muda entre ZAP e VivaReal) | `url` (absoluta) |
| preço | `pricingInfos[].price` com `businessType=SALE` (24/24) | `priceValue` em texto, ex. `"R$ 414.466"` (50/50); `oldPrice` quando o preço caiu |
| condomínio | `pricingInfos[].monthlyCondoFee` (19/24) | `properties[name=condominio]` (44/50) |
| IPTU | `pricingInfos[].yearlyIptu`, **anual** (16/24) | `properties[name=iptu]` (34/50) |
| área | `usableAreas[0]` (24/24) | `properties[name=size]`, ex. `"49m²"` (50/50) |
| quartos | `bedrooms[0]` (24/24) | `properties[name=rooms]` (50/50) |
| banheiros | `bathrooms[0]` (24/24) | `properties[name=bathrooms]` (50/50) |
| vagas | `parkingSpaces[0]` (24/24) | `properties[name=garage_spaces]` (48/50) |
| elevador | `"ELEVATOR"` em `amenities` (4/24) | "Elevador" dentro de `re_complex_features` (12/50) |
| bairro | `address.neighborhood` (24/24) | `locationDetails.neighbourhood` (50/50) |
| lat/lon | `address.point.approximateLat/Lon`, aproximado (raio de 250 m) (6/24) | **não tem** |
| descrição | **não vem na busca** (0/24; só os destaques `superPremium` trazem) | **não vem na busca** |
| fotos | `medias[].url` como template (`{action}`, `{width}x{height}`) | `images[].original` |
| tipo de anunciante | `account` sempre presente (`tier`, `publicationType`); "particular" ainda a definir | `professionalAd` (true = profissional) e o texto "Direto com o proprietário" |
| data de publicação | `createdAt` (ISO) | `date` (epoch) e `lastBumpAgeSecs` |

### Dado pessoal encontrado nas respostas (removido das fixtures)

- **glue-api:** `account.name`, `account.phones`, `account.licenseNumber` (CRECI), `account.websiteUrl`, `account.logoUrl`, `accountLink.name`, `listing.advertiserContact.phones`, `listing.whatsappNumber`. A descrição livre dos destaques traz nome de corretor ("Fulana – Corretora de Imóveis") e CRECI.
- **OLX:** `olxPay.transactionalSellerName` (nome do vendedor ou corretor) em todos os anúncios.

## Contradições resolvidas

1. **O ZAP exige headers ou IP especiais?** Do IP residencial, a glue-api respondeu com `x-domain`, `origin` e `referer` do portal e impersonate Chrome. Os filtros `priceMax`, `bedrooms` e `sort=MOST_RECENT` funcionam: todos os 24 itens vieram até R$ 500 mil, com 2+ quartos e em ordem de `createdAt` decrescente. Não testei se dá para tirar os headers. Testar isso exigiria requisições extras sem ganho, então ficam como estão.
2. **A OLX ainda tem `__NEXT_DATA__`?** Não. A página usa o App Router do Next.js, e os anúncios vêm em JSON (`"ads":[...]`) dentro do payload `self.__next_f.push`. Isso explica os relatos contraditórios: os dois lados estavam certos em momentos diferentes. Não é preciso raspar os cards do HTML.
3. **O fingerprint TLS faz diferença?** Faz. Com `requests` puro, ZAP, VivaReal e OLX deram 403; com `curl_cffi`, deram 200. O QuintoAndar aceitou os dois.
4. **O QuintoAndar tem os dados no `__NEXT_DATA__`?** A pergunta perdeu o sentido: o portal não atende Fortaleza. São 87 cidades em `supportedCities`, nenhuma no Ceará (a única do Nordeste é Salvador), com `isInSupportedCity: false` e `visibleHouses.total: 0`.

## Outros achados

- **A página da glue-api tem no máximo 24 itens**, mesmo pedindo `size=30`.
- **ZAP e VivaReal compartilham o inventário.** Os IDs são idênticos e só muda o link. Coletar os dois dobra as requisições e não traz anúncio novo.
- **Cobertura de tempo por página:** no ZAP, os 24 itens cobriram cerca de 11 h de anúncios novos na cidade toda; na OLX, os 50 cobriram cerca de 3,3 h (numa manhã de terça).
- **"Repasse" domina a faixa barata da OLX:** 30 dos 50 anúncios. O preço anunciado é o ágio, não o valor do imóvel (R$ 30–75 mil por 44 m²). O mesmo padrão aparece no ZAP.
- **Poucos anúncios caem nos bairros-alvo:** 3 de 24 no ZAP e 2 de 50 na OLX. O filtro por bairro fica no nosso lado, e a maior parte do que se coleta é descartada.

## Decisão (por portal)

| Portal | Recomendação |
| --- | --- |
| ZAP | **Usar.** glue-api com `curl_cffi` e os headers do portal. Fase 2. |
| VivaReal | **Não coletar à parte** (recomendado). Coletar só pelo ZAP e, se quiser, guardar também o link do VivaReal. **Depende do usuário.** |
| OLX | **Usar.** Ler o JSON `ads` do payload RSC, não o HTML dos cards. Fase 4. |
| QuintoAndar | **Sair do escopo** (recomendado) enquanto não atender Fortaleza. Registrado em `trabalhos-futuros.md`. **Depende do usuário.** |

## Consequências

- A Fase 2 passa a ser "coletor ZAP" (o VivaReal fica para a decisão pendente).
- A Fase 4 perde o QuintoAndar, se a recomendação for aceita. A deduplicação continua importante, porque a OLX tem anúncios que também estão no ZAP.
- A descrição não vem na busca de nenhum portal. A nota do LLM (Fase 6) vai precisar dela: ou pelo `includeFields` da glue-api, ou por uma requisição à página do anúncio, só para os que passaram no filtro.
- O filtro de raio de 1,5 km vai valer para poucos anúncios: só 6/24 no ZAP têm coordenada e a OLX não tem nenhuma. A lista de nomes de bairro é que vai fazer o trabalho.

## Decisões pendentes (usuário)

1. Coletar o VivaReal separado ou só pelo ZAP?
2. Tirar o QuintoAndar do escopo?
3. Número de páginas por rodada: o usuário perguntou sobre 10. Ver a proposta em `docs/story.md`, Fase 0, "Pendências".
