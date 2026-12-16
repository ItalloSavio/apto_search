# 0005 — Quem fala com o Telegram

- **Data:** 16/12/2026
- **Status:** aceita (decisão do usuário)
- **Muda:** `plano/01-arquitetura.md` e a Fase 3, que previam o n8n enviando e editando as mensagens

## Contexto

O alerta tem um álbum de 1 a 4 fotos e botões que mudam conforme o status. O nó Telegram do n8n só aceita estruturas fixas, e o nó HTTP do n8n não usa a credencial do Telegram (o token vai na URL). Fazer o n8n enviar exigiria um ramo por quantidade de fotos e botões fixos no workflow.

## Decisão

- **O `imovelspy` chama a Bot API do Telegram:** álbum, mensagem com botões, edição depois do clique, resposta ao clique e avisos de bloqueio. O token vem do `.env`.
- **O n8n continua orquestrando, sem regra de negócio:**
  - `[Casa] Agendador`: horário → `POST /runs` → `POST /alerts/send`;
  - `[Casa] Enviar alertas`: esvazia a fila de hora em hora;
  - `[Casa] Callbacks`: Telegram Trigger → `POST /feedback` com o update inteiro.
- **Estoque já coletado:** o comando único `imovelspy alerts backfill` põe na fila os anúncios ativos que passam no filtro e nunca foram alertados (decisão do usuário).

## Consequências

- O token fica em dois lugares: no `.env` (envio) e na credencial do n8n (o Telegram Trigger registra o webhook).
- Envio, formatação e clique são testados em Python com um Telegram falso.
- O `GET /alerts/pending` e o `POST /alerts/{id}/sent` continuam existindo, para conferência e para um eventual envio por fora.
- Depois que o workflow `[Casa] Callbacks` é ativado, o webhook dele desliga o `getUpdates`. Por isso o `telegram chat-id` precisa ser rodado antes.
