# Fase 2 — Coletor ZAP

**Objetivo:** primeiro coletor real. `imovelspy scrape --site zap` devolve anúncios de Fortaleza normalizados.

O VivaReal não é coletado: a Fase 0 mostrou que a glue-api devolve os mesmos anúncios (mesmos IDs) para os dois portais (ver `docs/decisoes/0001-prova-de-acesso.md` e `0002-escopo-de-portais-e-paginacao.md`).

## Atuação do Claude Code

1. `sites/zap.py` usando o que a Fase 0 descobriu (endpoint `glue-api.zapimoveis.com.br/v2/listings`, headers `x-domain`/`origin`/`referer`, paginação `size`/`from` com no máximo 24 por página).
2. Mandar na própria requisição só negócio, tipo, cidade, preço máximo e quartos, para trazer menos lixo. Banheiros e vagas **não** vão na requisição: são aplicados no nosso filtro, para que anúncios sem esses campos passem com a marca "dado faltando" (ver `00-contexto-e-decisoes.md`).
3. Ordenar por mais recentes e paginar conforme a regra de coleta educada do `CLAUDE.md`: até achar anúncio já visto (teto de 5 páginas), carga inicial de até 10, teto diário e freio de emergência. Limites lidos de `config/busca.yaml`.
4. `normalize()` tolerante a variação de nome de campo (o JSON desses portais muda entre deploys). Campo ausente vira `None`, nunca erro.
5. Validar o mínimo obrigatório (`id`, `url`, `preco`). Se mais de 50% dos itens falharem na validação, registrar `erro="schema"` em `source_runs`.
6. Gravar em `listings` (upsert por `id`), atualizar `last_seen`, marcar `ativo=false` o que sumiu há 3 rodadas.
7. Testes offline com a fixture da Fase 0: normalização campo a campo, anúncio com campos faltando, resposta vazia, resposta com schema quebrado.
8. Comando `imovelspy scrape --site zap --dry-run` imprime tabela resumida sem gravar.

Referência de leitura: README do ator `haketa/zapimoveis-scraper` (lista de campos e parâmetros).

## Critérios de aceite

- [ ] Rodada real traz anúncios de Fortaleza do ZAP.
- [ ] Teste da paginação: para no anúncio já visto, respeita o teto, e o freio de emergência suspende o portal num 403/429.
- [ ] Testes de normalização cobrindo pelo menos 10 campos.
- [ ] `source_runs` registra cada rodada com itens, novos e erro.
- [ ] `docs/adicionar-portal.md` escrito usando este coletor como exemplo.
- [ ] `docs/manutencao.md` com a entrada "campo renomeado no JSON" e "como atualizar a fixture".
- [ ] `docs/story.md` com a Fase 2.
