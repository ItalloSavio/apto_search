# Fase 0 — Prova de acesso

**Objetivo:** descobrir, do PC do usuário, quais portais respondem e em que formato, antes de escrever coletor nenhum.

**Duração esperada:** 1 sessão curta.

## Atuação do Claude Code

1. Criar `scripts/prova_acesso.py` (isolado, sem depender do pacote ainda) usando `curl_cffi` com `impersonate="chrome"`.
2. Para cada portal, uma única requisição de busca com os filtros de `00-contexto-e-decisoes.md` (compra, apartamento, Fortaleza, até R$ 500 mil, 2+ quartos):
   - ZAP: `glue-api.zapimoveis.com.br/v2/listings` com `portal=ZAP`. Descobrir no DevTools do site quais headers a página envia (ex.: `x-domain`, `origin`, `referer`) e replicar o mínimo necessário.
   - VivaReal: mesma API com `portal=VIVAREAL`.
   - OLX: página de busca de apartamentos à venda em Fortaleza. Verificar se existe `<script id="__NEXT_DATA__">` com os anúncios ou se é preciso ler o HTML renderizado (há relatos contraditórios).
   - QuintoAndar: página de compra em `fortaleza-ce-brasil`. Verificar `__NEXT_DATA__` e/ou a chamada XHR de busca.
3. Para cada um, registrar: status HTTP, tempo, formato (JSON API / `__NEXT_DATA__` / HTML), quantidade de anúncios, e quais campos existem (preço, condomínio, IPTU, área, quartos, banheiros, vagas, elevador, bairro, lat/lon, descrição, fotos, tipo de anunciante, data de publicação).
4. Testar também com `requests` puro para confirmar se o fingerprint TLS faz diferença (só registrar, não insistir).
5. Salvar uma resposta de cada portal que funcionou em `tests/fixtures/<portal>/busca_fortaleza.json|html`, **removendo nome, telefone, e-mail e CRECI de anunciante**.
6. Gerar `docs/decisoes/0001-prova-de-acesso.md` com a tabela de resultados e a recomendação por portal.

## Pausas e limites

Uma requisição por portal, pausa de 5 s entre portais. Se der 403/429/captcha, registrar e seguir; não repetir.

## Critérios de aceite

- [ ] Tabela com os 4 portais preenchida (status, formato, nº de anúncios, campos disponíveis).
- [ ] Ao menos ZAP ou VivaReal respondendo com anúncios de Fortaleza.
- [ ] Fixtures salvas e sem dado pessoal.
- [ ] Contradições resolvidas: ZAP exige ou não headers/IP especiais? OLX ainda tem `__NEXT_DATA__`?
- [ ] `docs/story.md` criado com a entrada da Fase 0.

## Se der errado

Se nenhum portal responder do PC: parar, registrar e me avisar. Não seguir para a Fase 1 sem decisão nova.
