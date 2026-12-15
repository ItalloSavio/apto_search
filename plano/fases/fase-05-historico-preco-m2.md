# Fase 5 — Histórico de preço e preço do m²

**Objetivo:** cada alerta mostra se o preço é bom para o bairro, há quanto tempo o imóvel está à venda, e o bot avisa quando o preço cai.

## Atuação do Claude Code

1. `price_history`: gravar nova linha só quando o preço muda.
2. Alerta de queda: imóvel já alertado (status diferente de `descartado`) cujo preço caiu ≥ 2% → alerta `queda_preco` com "Baixou R$ X (era R$ Y)". Descartado por motivo `Preço` também recebe alerta de queda (pode ter virado negócio).
3. Tempo no mercado: usar data de publicação do portal quando existir; senão, `first_seen`. Mostrar "no mercado há N dias". Acima de 90 dias, marcar "parado há muito tempo: margem para negociar".
4. `bairro_stats`: mediana do R$/m² por bairro com todos os anúncios ativos coletados (inclusive os que não passaram no filtro de preço, para a mediana ser do bairro e não da sua faixa). Exigir n ≥ 8; abaixo disso, não comparar. Recalcular 1x por dia.
5. Mensagem: "R$ 5.385/m², 12% abaixo da mediana do bairro (n=34)".
6. Para isso, a coleta passa a buscar o bairro inteiro sem teto de preço **uma vez por dia** (rodada das 8h), e só com filtros nas demais. Respeitar os limites de coleta do `CLAUDE.md`.
7. Testes: cálculo da mediana, n insuficiente, queda de preço, imóvel sem área.

## Critérios de aceite

- [ ] Alerta de queda funcionando com teste e com um caso real ou simulado.
- [ ] Mensagens mostram R$/m² e comparação quando n ≥ 8.
- [ ] `docs/processo.md` e `docs/arquitetura.md` atualizados; `docs/story.md` com a Fase 5.
