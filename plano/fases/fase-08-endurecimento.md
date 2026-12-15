# Fase 8 — Endurecimento

**Objetivo:** deixar o projeto confiável para rodar meses sem atenção e fácil de manter na mão.

## Atuação do Claude Code

1. Backup diário do `data/apto.db` (cópia datada, manter 14 dias) e comando de restauração.
2. `imovelspy doctor`: checa `.env`, banco, serviço, token do bot, cada portal (uma requisição leve), LLM. Saída legível.
3. Teste de regressão: rodar todos os coletores sobre as fixtures e comparar com um snapshot esperado.
4. Log estruturado em `data/logs/` com rotação; sem tokens no log.
5. Subir o serviço automaticamente com o PC (serviço do sistema ou tarefa agendada, conforme o SO do usuário: perguntar).
6. Revisão de consistência de toda a pasta `docs/`: o que está escrito bate com o código? Corrigir divergências.
7. `docs/story.md`: seção final "Como reconstruir o projeto do zero", juntando os "Se fosse fazer na mão" de todas as fases num roteiro único.
8. Revisar `trabalhos-futuros.md`: agrupar, priorizar e marcar o que já foi feito.

## Critérios de aceite

- [ ] `imovelspy doctor` verde.
- [ ] Restaurar backup testado.
- [ ] Serviço sobe sozinho após reiniciar o PC.
- [ ] Docs revisados; roteiro de reconstrução completo em `docs/story.md`.
