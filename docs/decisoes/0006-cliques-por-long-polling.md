# 0006 — Cliques nos botões por long polling

- **Data:** 16/12/2026
- **Status:** aceita (decisão do usuário)
- **Substitui:** a parte de callbacks do ADR 0005 (workflow `[Casa] Callbacks`)

## Contexto

O plano previa o n8n recebendo os cliques por um Telegram Trigger (webhook), com uma credencial do Telegram do Apto Hunter. Na prática, o n8n do usuário só aceita uma credencial de Telegram, e ela é do Job Hunter, que tem prioridade.

## Decisão

- O `imovelspy serve` busca os cliques direto no Telegram, por **long polling** (`getUpdates` com `timeout=25`), numa thread de fundo (`imovelspy/cliques.py`). Cada clique vai para `envio.processar_clique`, o mesmo código do `POST /feedback`.
- Só cliques são pedidos (`allowed_updates=["callback_query"]`). O `offset` avança antes de processar, para que um clique com erro não trave a fila.
- O workflow `[Casa] Callbacks` foi removido. O n8n fica com `[Casa] Agendador` e `[Casa] Enviar alertas`, que só fazem HTTP e **não usam credencial do Telegram**.

## Consequências

- O Job Hunter não é tocado, e o Apto Hunter não precisa de URL pública nem de webhook.
- Os cliques só são processados com o `imovelspy serve` no ar. Clique feito com ele parado fica guardado no Telegram por até 24 h e é tratado quando o serviço volta.
- Não pode haver webhook no bot, nem dois `serve` ao mesmo tempo: o Telegram responde 409 e o ouvinte avisa no log.
- O `/health` mostra `ouvinte_cliques` (ligado e quantos cliques processou).
- O `imovelspy telegram chat-id` também usa `getUpdates`. Se rodar com o `serve` no ar, os dois disputam as atualizações: pare o serviço antes.
