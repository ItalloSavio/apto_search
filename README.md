# Apto Hunter — plano de construção

Bot pessoal que busca apartamentos à venda em Fortaleza nos portais (ZAP, VivaReal, OLX, QuintoAndar), filtra, pontua e avisa no Telegram. Sem front-end.

Este pacote é o plano para o Claude Code executar, fase por fase. Pesquisa completa e decisões: doc "Bot de busca de apartamentos — pesquisa e proposta".

## Como usar

1. Crie o repositório `apto-hunter` (separado do Job Hunter) e copie estes arquivos para a raiz.
2. O `CLAUDE.md` fica na raiz: é o que o Claude Code lê primeiro em toda sessão.
3. Para cada fase, abra o Claude Code e diga: "Execute a fase N conforme `plano/fases/fase-NN-*.md`". Uma fase por sessão.
4. Ao fim de cada fase, revise os critérios de aceite e a entrada da fase em `docs/story.md` antes de seguir.

## Arquivos

| Arquivo | Para quê |
| --- | --- |
| `CLAUDE.md` | Regras permanentes do projeto para o Claude Code |
| `plano/00-contexto-e-decisoes.md` | O que já foi decidido e por quê. Fonte da verdade dos filtros |
| `plano/01-arquitetura.md` | Componentes, modelo de dados, fluxo |
| `plano/02-telegram-feedback.md` | Como o bot conversa, botões, estados e histórico |
| `plano/03-guia-pasta-docs.md` | O que a pasta `docs/` deve conter e quando atualizar |
| `plano/fases/fase-00` a `fase-08` | Uma fase por arquivo: objetivo, atuação do Claude Code, entregáveis, aceite |
| `trabalhos-futuros.md` | Ideias, regras e produtos fora do escopo atual. Vai crescendo |

## Fases

| Fase | Nome | Resultado visível |
| --- | --- | --- |
| 0 | Prova de acesso | Relatório dizendo quais portais respondem do seu PC |
| 1 | Fundação | Repo, pacote `imovelspy` vazio mas testável, config, CI local |
| 2 | Coletor ZAP + VivaReal | `imovelspy scrape --site zap` devolve anúncios normalizados |
| 3 | MVP no Telegram | Anúncio novo que passa no filtro chega no bot novo |
| 4 | OLX + QuintoAndar + deduplicação + alarme | 4 portais, sem repetidos, aviso de fonte quebrada |
| 5 | Histórico de preço e preço do m² | Alerta de queda, tempo no mercado, "abaixo da média do bairro" |
| 6 | Nota e sinais de risco por LLM | Só alerta acima do corte; riscos destacados |
| 7 | Feedback organizado e resumo semanal | Status por anúncio, motivos, histórico, `/pipeline`, resumo de domingo |
| 8 | Endurecimento | Runbook revisado, testes de regressão, rotina de manutenção |
