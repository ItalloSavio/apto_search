# Fase 7 — Feedback organizado e resumo semanal

**Objetivo:** o Telegram vira o painel de acompanhamento: status por imóvel, motivos, notas de visita, histórico completo e resumo de domingo. Especificação em `plano/02-telegram-feedback.md`.

## Atuação do Claude Code

1. Todos os status e botões de `02-telegram-feedback.md`, incluindo teclado de motivos de descarte, `↩️ Desfazer`, nota de visita (1–5) e comentário livre.
2. Comentário livre: guardar no serviço um "contexto pendente" (`aguardando_nota_de=<cluster_id>`, expira em 10 min) para a próxima mensagem de texto virar nota daquele imóvel.
3. Edição da mensagem original após cada clique, mostrando o status atual.
4. Comandos: `/pipeline`, `/interessa`, `/historico <id>`, `/descartados [semana]`, `/saude`, `/rodar`, `/exportar` (CSV enviado como documento).
5. Imóvel que sumiu do portal com status `interessa`/`contato`/`visita_marcada` → mensagem "Saiu do ar: <imóvel>. Marcar como vendido?".
6. `[Casa] Resumo semanal`: domingo 20h, conteúdo de `02-telegram-feedback.md`, gerado em `/reports/weekly`.
7. Testes: máquina de estados, desfazer, contexto de nota expirando, geração do resumo com dados fictícios.

## Critérios de aceite

- [ ] Todo clique gera linha em `feedback_events`; `/historico` mostra a linha do tempo completa.
- [ ] Resumo semanal chega no domingo (ou via `/rodar resumo` para testar).
- [ ] `docs/adicionar-recurso.md` com "novo comando", "novo motivo de descarte", "novo item no resumo"; `docs/story.md` com a Fase 7.
