# Fase 6 — Nota e sinais de risco por LLM

**Objetivo:** cada imóvel novo que passou nos filtros recebe nota de 0 a 10, motivos e sinais de risco. Só alerta acima do corte.

## Atuação do Claude Code

1. `prompts/nota_v1.md`: prompt versionado. Entrada: dados normalizados, descrição, até 4 fotos (URLs), R$/m² vs bairro, tempo no mercado. Saída em JSON validado por pydantic:
   ```json
   {"nota": 0-10, "motivos": ["..."], "riscos": [{"tipo": "...", "trecho": "..."}], "dado_faltando": ["..."]}
   ```
2. Sinais de risco que o prompt deve procurar e citar com o trecho da descrição: só à vista / não financia, inventário, espólio, leilão, usucapião, documentação pendente ou "em regularização", ocupado/inquilino, imóvel na planta vendido como pronto, preço muito abaixo do bairro (possível golpe), "permuta", ausência de matrícula.
3. `pipeline/scoring.py`: chamada ao provedor do `.env`, timeout, 1 retry, cache por `cluster_id` + `prompt_versao`. Se o LLM falhar, o alerta sai **sem nota** com a marca "nota indisponível" (nunca bloquear alerta por causa do LLM).
4. Corte configurável em `config/busca.yaml` (`nota_minima: 6`). Abaixo do corte: não alerta, mas fica visível em `/exportar`.
5. Custo: só pontuar anúncios novos que passaram nos filtros. Registrar tokens/custo estimado por rodada em `source_runs` ou tabela própria.
6. Testes com respostas de LLM gravadas (sem chamar API no CI): JSON válido, JSON inválido, timeout.

## Critérios de aceite

- [ ] Alertas mostram nota, motivos e riscos com trecho.
- [ ] Desligar o LLM (`LLM_PROVIDER=none`) mantém os alertas funcionando.
- [ ] `docs/adicionar-recurso.md` com "mudar o prompt" (criar `nota_v2.md`, não editar a v1); `docs/manutencao.md` com "LLM fora do ar ou caro"; `docs/story.md` com a Fase 6.
