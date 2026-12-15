# 0002 — Escopo de portais e regra de paginação

- **Data:** 15/12/2026
- **Status:** aceita (decisão do usuário)
- **Depende de:** 0001-prova-de-acesso

## Contexto

A prova de acesso (ADR 0001) mostrou três coisas:

1. O VivaReal devolve os mesmos anúncios (mesmos IDs) que o ZAP.
2. O QuintoAndar não atende Fortaleza.
3. Uma página cobre pouco tempo de anúncios novos: cerca de 11 h no ZAP e 3,3 h na OLX. A regra antiga, de 1 página ou 2 se a primeira viesse toda nova, deixaria buracos na noite (das 20h às 8h).

## Decisão

**Portais:** só **ZAP** e **OLX**.
- O VivaReal não é coletado à parte, porque é o mesmo inventário do ZAP.
- A OLX fica porque tem anúncios de particulares, que não aparecem no ZAP.
- O QuintoAndar sai do escopo e vai para `trabalhos-futuros.md`.

**Paginação, com margem de segurança.** A regra vale no `CLAUDE.md` e os números ficam em `config/busca.yaml`:

| Item | Valor |
| --- | --- |
| Rodada normal | pagina até achar um anúncio já visto; teto de 5 páginas por portal |
| Carga inicial | uma vez por portal, até 10 páginas |
| Pausa entre páginas | 3 a 8 s (aleatória) |
| Pausa entre portais | 10 a 20 s |
| Teto diário | 25 requisições por portal, fora da carga inicial |
| Freio de emergência | um 403, 429 ou captcha suspende o portal por 24 h, sem retry, e gera aviso no Telegram |

## Por que esses números

- **Até achar um conhecido:** na maioria das rodadas a parada vem na página 1 ou 2. As 5 páginas só acontecem depois de uma noite movimentada.
- **25 por dia:** são 4 rodadas × 5 páginas = 20 no pior caso, mais uma folga para `/rodar` manual. Um humano navegando faz mais que isso.
- **Freio de emergência:** se o portal mostrar que não gostou, paramos antes de virar bloqueio do IP de casa. O IP residencial é o que faz o projeto funcionar.

## Consequências

- Fase 2: coletor só do ZAP, já com essa paginação e com testes do freio.
- Fase 4: OLX + deduplicação; não há mais o QuintoAndar.
- O filtro de raio quase não terá coordenada para usar (a OLX não tem; o ZAP tem em ~25% dos anúncios). A lista de nomes de bairro é o filtro principal.
- As fixtures `vivareal/` e `quintoandar/` da Fase 0 ficam como registro da prova, mas nenhum coletor as usa.
