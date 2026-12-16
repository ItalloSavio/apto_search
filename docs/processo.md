# Processo (ponta a ponta)

Como o sistema funciona hoje, na ordem em que as coisas acontecem. Etapas marcadas *(pendente)* ainda não existem.

## Visão geral (Fase 3)

```
n8n [Casa] Agendador (8h, 12h, 16h, 20h)
  └─ POST /runs ─► coleta ZAP ─► grava listings ─► filtro nos NOVOS ─► alerts (fila)
  │                    └─ bloqueio/erro de schema ─► aviso no Telegram
  └─ POST /alerts/send ─► Telegram: álbum (até 4 fotos) + texto com ⭐/👎
n8n [Casa] Enviar alertas (de hora em hora, 8h–23h) ─► POST /alerts/send (o que sobrou)
Você clica ⭐ ou 👎 ─► Telegram ◄── imovelspy serve (getUpdates, long polling)
  └─ processar_clique ─► feedback_events + user_status ─► edita a mensagem
```

O n8n só agenda e chama o serviço por HTTP, sem credencial do Telegram. Quem filtra, formata, envia, recebe os cliques e grava é o `imovelspy` (ADR 0005 e 0006).

## 1. Agendamento

O workflow `[Casa] Agendador` chama `POST /runs` às 8h, 12h, 16h e 20h (fuso America/Fortaleza) e, em seguida, `POST /alerts/send`. Os horários estão no próprio workflow e espelham `config/busca.yaml > coleta.horarios`.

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

## 5. Filtros

Código: `pipeline/filters.py` (`Filtro.avaliar`). Só os anúncios **novos** da rodada são avaliados; o estoque antigo entrou na fila uma vez, com `imovelspy alerts backfill`.

1. **Preço** acima de `preco_max`, ou **quartos/banheiros/vagas** abaixo do mínimo: reprova. Campo **ausente** passa, com a marca "⚠️ Dado faltando".
2. **Bairro**, na ordem:
   - nome normalizado (sem acento, minúsculo, hífen vira espaço) de um bairro principal passa; `sinonimos` traduz antes (Gentilândia = Benfica);
   - senão, **com coordenada**: passa se estiver a até 1,5 km (haversine) do centroide de um bairro principal (`config/bairros.yaml`, ADR 0004);
   - senão, **sem coordenada**: passa se o nome estiver em `arredores_por_nome`.
3. Elevador: só informativo.

Na primeira análise do estoque, 36 de 211 passaram: 18 pelo nome e 18 pelo raio. A maioria dos reprovados foi por bairro (172) e por banheiros (95).

## 5b. Fila de alertas

Anúncio novo que passou ganha um cluster (por enquanto, um por anúncio; a deduplicação da Fase 4 junta) e uma linha em `alerts` com `enviado_em` vazio. Um índice único (`cluster_id` com `tipo='novo'`) garante que nenhum imóvel entra na fila duas vezes.

## 6. Histórico de preço e estatística de bairro *(pendente — Fase 5)*

## 7. Nota e riscos (LLM) *(pendente — Fase 6)*

## 8. Alerta no Telegram

`POST /alerts/send` (ou `imovelspy alerts send`) pega até 20 pendentes. Para cada um:

1. Envia as fotos: até 4, como álbum (`sendMediaGroup`), ou `sendPhoto` se houver uma só. Se a foto falhar, o alerta segue só com o texto.
2. Envia o texto com os botões ⭐ Interessa / 👎 Descartar (`callback_data = fb:<cluster>:<ação>`).
3. Só então marca `enviado_em` e `telegram_message_id`, e põe o imóvel em `user_status = novo`. Se o texto falhar, o alerta continua pendente, com o erro em `alerts.erro`.

Há 1 s de pausa entre alertas (limite do Telegram). O formato da mensagem está em `alertas.formatar`, ainda sem nota e sem riscos (Fases 5 e 6).

## 9. Clique nos botões

O `imovelspy serve` mantém uma thread (`cliques.OuvinteCliques`) chamando `getUpdates` com espera de 25 s, só para cliques. Cada clique vai para `envio.processar_clique`, o mesmo código do `POST /feedback`, que:

1. ignora cliques de outro chat que não o `TELEGRAM_CHAT_ID`;
2. grava o evento em `feedback_events` (`de` → `para`) e atualiza `user_status`; clicar de novo no mesmo status não gera evento;
3. edita a mensagem original: acrescenta a linha "Status" e marca o botão ativo com ✅;
4. responde o clique (o "Marcado: …" que aparece no topo do Telegram).

Nesta fase só existem `interessa` e `descartado` (sem motivo). Os outros status e motivos vêm na Fase 7.

## 10. Relatórios *(pendente — Fase 7)*

## Monitoramento

`GET /health` mostra, por portal, a última rodada, se está suspenso e quantas requisições fez hoje.
