# Processo (ponta a ponta)

Como o sistema funciona hoje, na ordem em que as coisas acontecem. Etapas marcadas *(pendente)* ainda não existem.

## 1. Agendamento *(pendente — Fase 3)*

O n8n (`[Casa] Agendador`) chama `POST /runs` às 8h, 12h, 16h e 20h. Horários em `config/busca.yaml > coleta.horarios`.

## 2. Coleta *(ZAP pronto; OLX na Fase 4)*

Comando: `imovelspy scrape --site zap` (um portal) ou `imovelspy run` (todos os prontos, um por vez, com pausa aleatória de 10–20 s entre eles). Código: `imovelspy/coleta.py > coletar_portal`.

Uma rodada em um portal:

1. **Suspenso?** Se o portal teve bloqueio (403/429/captcha) nas últimas 24 h (`repo.suspenso_ate`), a rodada é pulada sem nenhuma requisição.
2. **Que tipo de rodada?** Sem nenhum anúncio do portal no banco, é a **carga inicial**: até 10 páginas e o teto diário não vale. Senão, é **rodada normal**: até 5 páginas. `--dry-run` busca só 1 página e não grava anúncios.
3. **Página a página** (`Site.search(busca, pagina)`, mais recentes primeiro). A `SessaoPortal` cuida de:
   - pausa de 3–8 s entre páginas;
   - teto de 25 requisições/dia por portal (`TetoDiarioAtingido`);
   - até 2 novas tentativas só em erro de rede;
   - freio de emergência: 403/429/captcha levanta `PortalBloqueou`, sem nova tentativa.
4. **Para quando:**
   - a página traz um anúncio já visto no banco (`achou_conhecido`);
   - a página vem vazia (`fim_da_busca`). Página curta não para: a glue-api às vezes devolve 21 de 24;
   - bateu o teto de páginas (`teto_de_paginas`);
   - mais da metade da página é inválida (`schema`);
   - ou deu bloqueio, teto diário ou erro.
5. **Grava** os anúncios válidos (upsert por id: novo entra com `first_seen`; conhecido atualiza campos, `last_seen` e volta a `ativo=1`).
6. **Marca ausentes** (ADR 0003): anúncio publicado depois do mais antigo da rodada que não veio soma 1 em `rodadas_ausente`; com 3 vira `ativo=0`. Só em rodada sem erro.
7. **Registra a rodada** em `source_runs`: itens, novos, requisições, carga inicial, dry-run, bloqueio e erro. A linha com `bloqueio` é o que suspende o portal. *(Aviso no Telegram: Fase 3.)*

## 3. Normalização *(ZAP pronto)*

Cada coletor converte o anúncio cru em `Listing` (`Site.normalize`). A leitura tolera nome de campo diferente e campo ausente (vira `None`). Mínimo obrigatório para gravar: id, URL e preço. Anúncio sem isso conta como inválido; mais de 50% inválidos na rodada grava `erro="schema"`. Nenhum dado pessoal de anunciante é copiado; só `anunciante_tipo`.

No ZAP: IPTU vem anual e é dividido por 12; quartos e área vêm como lista (`[2]`); a URL vem relativa; `elevador` é `True` quando `ELEVATOR` está nas amenidades, senão `None` (não informado); `contractType` `REAL_ESTATE` vira `imobiliaria` e `OWNER` vira `particular`.

## 4. Deduplicação *(pendente — Fase 4)*

## 5. Filtros *(pendente — Fase 3)*

Valores em `config/busca.yaml > filtros` e `bairros`.

## 6. Histórico de preço e estatística de bairro *(pendente — Fase 5)*

## 7. Nota e riscos (LLM) *(pendente — Fase 6)*

## 8. Alerta no Telegram *(pendente — Fase 3)*

## 9. Feedback *(pendente — Fase 7)*

## 10. Relatórios *(pendente — Fase 7)*

## Monitoramento

`GET /health` mostra, por portal, a última rodada, se está suspenso e quantas requisições fez hoje.
