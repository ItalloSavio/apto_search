# Processo (ponta a ponta)

Como o sistema funciona hoje, na ordem em que as coisas acontecem. Etapas marcadas *(pendente)* ainda não existem.

## 1. Agendamento *(pendente — Fase 3)*

O n8n (`[Casa] Agendador`) chama `POST /runs` às 8h, 12h, 16h e 20h. Horários em `config/busca.yaml > coleta.horarios`.

## 2. Coleta *(base pronta; coletores nas Fases 2 e 4)*

Um portal por vez, na ordem de `coleta.portais` (zap, depois olx), com pausa aleatória de 10–20 s entre eles.

Para cada portal, o que já está implementado em `http.py` e `store/repo.py`:

1. Se o portal teve bloqueio (403/429/captcha) nas últimas 24 h (`repo.suspenso_ate`), ele é pulado.
2. A sessão (`SessaoPortal`) começa sabendo quantas requisições o portal já recebeu hoje (`repo.requisicoes_hoje`). Ao chegar em 25, levanta `TetoDiarioAtingido` e o portal para até o dia seguinte. Na carga inicial o teto não vale.
3. Entre páginas, pausa aleatória de 3–8 s. A primeira página não espera.
4. Erro de rede (timeout, conexão): até 2 novas tentativas, com espera de 2 s e 4 s.
5. Resposta 403, 429 ou página de captcha: `PortalBloqueou`, sem nova tentativa. A rodada é gravada em `source_runs` com `bloqueio` preenchido, o que suspende o portal por 24 h. *(Aviso no Telegram: Fase 3.)*

Paginação *(pendente — Fase 2)*: rodada normal para no primeiro anúncio já visto (teto de 5 páginas); carga inicial (banco vazio para o portal) vai até 10 páginas.

## 3. Normalização *(pendente — Fase 2)*

Cada coletor converte o anúncio cru em `Listing` (`Site.normalize`). Sem dado pessoal de anunciante.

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
