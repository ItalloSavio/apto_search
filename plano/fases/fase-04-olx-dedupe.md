# Fase 4 — OLX, deduplicação e alarme

**Objetivo:** 2 portais (ZAP e OLX), um imóvel físico aparece uma vez só, e o bot avisa quando uma fonte quebra.

O QuintoAndar saiu do escopo (não atende Fortaleza) e o VivaReal é o mesmo inventário do ZAP. Ver `docs/decisoes/0002-escopo-de-portais-e-paginacao.md`.

## Atuação do Claude Code

1. `sites/olx.py`, seguindo `docs/adicionar-portal.md` (que deve ser corrigido se algo estiver errado nele). A OLX não tem `__NEXT_DATA__`: os anúncios estão no JSON `"ads":[...]` dentro do payload `self.__next_f.push` (ver ADR 0001).
2. Fixture e testes, como na Fase 2. `anunciante_tipo` vem de `professionalAd` (`false` → particular).
3. `pipeline/dedupe.py` com a regra de `01-arquitetura.md`. Cada anúncio ganha `cluster_id`; alertas, status e feedback passam a ser por `cluster_id`. Mensagem mostra "Portais: ZAP, OLX". A OLX não traz coordenada, então a regra por bairro/área/quartos/preço é a que vale entre ZAP e OLX.
4. Migração de dados: anúncios já existentes ganham cluster.
5. Alarme: se um portal tiver 0 itens ou erro em 2 rodadas seguidas, mandar uma mensagem `⚠️ Fonte <portal> sem resultados desde <hora>. Ver /saude.` (uma vez por incidente, não a cada rodada).
6. Comando `/saude` (workflow `[Casa] Comandos`) lendo `/health`.
7. Rodar portais em sequência, com pausa entre eles; erro em um não derruba o outro.

Referências de leitura: atores `solidcode/olx-brazil-scraper`, `don.eich/brazil-realestate-multiportal`; post dev.to "Scraping OLX and the marketplaces that block datacenter IPs".

## Critérios de aceite

- [ ] ZAP e OLX coletam numa rodada real.
- [ ] Teste de deduplicação com casos: mesmo imóvel em 2 portais, imóveis vizinhos parecidos que NÃO são o mesmo.
- [ ] Alarme testado simulando fonte vazia.
- [ ] `docs/adicionar-portal.md` revisado com o aprendizado da OLX; `docs/manutencao.md` com "fonte zerada" e "403/429"; `docs/story.md` com a Fase 4.
