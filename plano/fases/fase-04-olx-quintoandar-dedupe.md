# Fase 4 — OLX, QuintoAndar, deduplicação e alarme

**Objetivo:** 4 portais, um imóvel físico aparece uma vez só, e o bot avisa quando uma fonte quebra.

## Atuação do Claude Code

1. `sites/olx.py` e `sites/quintoandar.py`, seguindo `docs/adicionar-portal.md` (que deve ser corrigido se algo estiver errado nele).
2. Fixture e testes para cada um, como na Fase 2.
3. `pipeline/dedupe.py` com a regra de `01-arquitetura.md`. Cada anúncio ganha `cluster_id`; alertas, status e feedback passam a ser por `cluster_id`. Mensagem mostra "Portais: ZAP, OLX".
4. Migração de dados: anúncios já existentes ganham cluster.
5. Alarme: se um portal tiver 0 itens ou erro em 2 rodadas seguidas, mandar uma mensagem `⚠️ Fonte <portal> sem resultados desde <hora>. Ver /saude.` (uma vez por incidente, não a cada rodada).
6. Comando `/saude` (workflow `[Casa] Comandos`) lendo `/health`.
7. Rodar portais em sequência, com pausa entre eles; erro em um não derruba os outros.

Referências de leitura: atores `solidcode/olx-brazil-scraper`, `don.eich/brazil-realestate-multiportal`, `scrapers_lat/quintoandar-scraper`; post dev.to "Scraping OLX and the marketplaces that block datacenter IPs".

## Critérios de aceite

- [ ] Os 4 portais coletam numa rodada real.
- [ ] Teste de deduplicação com casos: mesmo imóvel em 2 portais, imóveis vizinhos parecidos que NÃO são o mesmo.
- [ ] Alarme testado simulando fonte vazia.
- [ ] `docs/adicionar-portal.md` revisado com o aprendizado de OLX e QuintoAndar; `docs/manutencao.md` com "fonte zerada" e "403/429"; `docs/story.md` com a Fase 4.
