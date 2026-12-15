# Fase 3 — MVP no Telegram

**Objetivo:** fluxo ponta a ponta funcionando com ZAP + VivaReal: anúncio novo que passa no filtro chega no bot novo, com botões básicos.

## Pré-requisito do usuário

Criar um bot novo no BotFather (nome sugerido: "Apto Hunter"), guardar o token no `.env` do projeto. Não reaproveitar o bot do Job Hunter.

## Atuação do Claude Code

1. `pipeline/filters.py`: aplica `config/busca.yaml`. Regras de bairro de `00-contexto-e-decisoes.md`: nome normalizado, Gentilândia → Benfica, raio de 1,5 km quando há coordenada, lista de vizinhos quando não há. Campo ausente passa com marca "dado faltando".
2. `config/bairros.geojson` (ou `.yaml`) com o centroide de cada bairro principal. Obter de fonte aberta (OpenStreetMap/Nominatim, uma consulta por bairro, com cache) e versionar o resultado. Registrar a fonte em `docs/decisoes/`.
3. `pipeline/geo.py`: haversine e "bairro principal mais próximo".
4. Fila de alertas: anúncio novo + passou no filtro → linha em `alerts` pendente.
5. Endpoints `/runs`, `/alerts/pending`, `/alerts/{id}/sent`, `/feedback` (só `interessa` e `descartado` sem motivo nesta fase).
6. Workflows n8n (exportar JSON em `n8n/`), todos com prefixo `[Casa]` e tag `casa`:
   - `[Casa] Agendador`: Schedule 8h/12h/16h/20h → POST `/runs` → dispara envio.
   - `[Casa] Enviar alertas`: GET `/alerts/pending` → Telegram (media group + mensagem com botões ⭐/👎) → POST `/alerts/{id}/sent`.
   - `[Casa] Callbacks`: Telegram Trigger (callback_query) → POST `/feedback` → editar mensagem com o status.
7. Mensagem no formato de `02-telegram-feedback.md`, sem nota nem riscos ainda.
8. Testes: filtros (casos de borda de bairro, raio, campo ausente), formatação da mensagem.

## Critérios de aceite

- [ ] Rodada real gera pelo menos 1 alerta no Telegram (ou relatório explicando por que 0 passou).
- [ ] Nenhum anúncio é alertado duas vezes.
- [ ] Botões ⭐ e 👎 gravam evento em `feedback_events` e editam a mensagem.
- [ ] Workflows exportados em `n8n/` e nada do Job Hunter alterado.
- [ ] `docs/processo.md` descreve o fluxo completo; `docs/operacao.md` explica importar os workflows; `docs/story.md` com a Fase 3.
