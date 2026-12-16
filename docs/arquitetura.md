# Arquitetura (estado atual)

Este arquivo descreve o que **existe hoje**. O plano completo está em `plano/01-arquitetura.md`.

Situação após a Fase 3: fluxo ponta a ponta com o ZAP. Coleta, filtro, fila de alertas, envio ao Telegram e recebimento dos cliques pelo próprio `imovelspy` (ADR 0005 e 0006), botões ⭐/👎 e dois workflows `[Casa]` no n8n, sem credencial do Telegram. Ainda não há OLX, deduplicação, histórico de preço nem nota.

## Componentes

```
config/busca.yaml ──► config.py (carregar_busca) ──► BuscaConfig (pydantic)
                                                          │
cli.py (Typer) ──────────────┬────────────────────────────┤
  scrape / run / serve / db  │                            │
                             ▼                            ▼
                         api.py (FastAPI)            http.py (SessaoPortal)
                           GET /health                 curl_cffi, pausas, teto,
                             │                         PortalBloqueou
                             ▼                            │
                      store/repo.py ◄──── sites/base.py (Site) ── sites/zap.py, olx.py (fases 2 e 4)
                             │
                      store/db.py + migrations/*.sql ──► data/apto.db (SQLite)
```

| Arquivo | Responsabilidade |
| --- | --- |
| `src/imovelspy/models.py` | `Listing`, `SourceRun`, `BuscaConfig` e suas partes |
| `src/imovelspy/config.py` | Lê e valida `busca.yaml`; lê `.env`; caminhos padrão |
| `src/imovelspy/http.py` | `SessaoPortal`: TLS de Chrome, pausas, teto diário, retry de rede, `PortalBloqueou`, `TetoDiarioAtingido` |
| `src/imovelspy/sites/base.py` | Classe abstrata `Site` (`name`, `por_pagina`, `search(busca, pagina)`, `normalize`) e `ErroSchema` |
| `src/imovelspy/sites/zap.py` | Coletor do ZAP (glue-api) |
| `src/imovelspy/sites/__init__.py` | Registro `SITES` (`zap`) |
| `src/imovelspy/coleta.py` | `coletar_portal`: uma rodada em um portal (paginação, gravação, ausentes, `source_runs`) |
| `src/imovelspy/pipeline/filters.py` | `Filtro.avaliar(listing) -> Resultado` (passou, reprovas, faltando, bairro_alvo, via) |
| `src/imovelspy/pipeline/geo.py` | haversine, `carregar_centroides`, `mais_proximo` |
| `src/imovelspy/alertas.py` | fila (`enfileirar_novos`, `backfill`), `formatar`, `teclado`, `interpretar_callback` |
| `src/imovelspy/envio.py` | `enviar_pendentes` (fila → Telegram) e `processar_clique` |
| `src/imovelspy/telegram.py` | cliente da Bot API; erros nunca carregam o token |
| `config/bairros.yaml` | centroide dos 10 bairros principais (OSM, ADR 0004) |
| `src/imovelspy/cliques.py` | `OuvinteCliques`: thread de long polling dos cliques, ligada pelo `serve` |
| `n8n/*.json` | workflows `[Casa] Agendador` e `[Casa] Enviar alertas` (só HTTP) |
| `src/imovelspy/texto.py` | `normalizar()` de nomes (sem acento, minúsculo, sem hífen) |
| `src/imovelspy/store/db.py` | Conexão SQLite e migrações numeradas |
| `src/imovelspy/store/migrations/` | `0001_init.sql` (todas as tabelas), `0002_publicacao_e_ausencia.sql`, `0003_alertas.sql` |
| `src/imovelspy/store/repo.py` | `source_runs` (rodada, requisições do dia, suspensão) e `listings` (upsert, ids conhecidos, ausentes) |
| `src/imovelspy/api.py` | `create_app()` com `/health` |
| `src/imovelspy/cli.py` | Comando `imovelspy` |

## Banco (SQLite, `data/apto.db`)

Tabelas criadas em `0001_init.sql`: `listings`, `clusters`, `price_history`, `bairro_stats`, `scores`, `alerts`, `user_status`, `feedback_events`, `source_runs`, mais `schema_migrations` (controle de migração).

Convenções:
- Datas em texto ISO 8601 com fuso (`2026-12-15T13:00:00+00:00`).
- Booleanos em `INTEGER` 0/1. Listas (`fotos`, `motivos`, `riscos`) em texto JSON.
- `listings.id` = `"<portal>:<id_portal>"`. `anunciante_tipo` só aceita `imobiliaria`, `particular` ou `desconhecido` (CHECK no banco).

Colunas além do plano:
- `source_runs.requisicoes`, `carga_inicial` e `bloqueio` (Fase 1): o que o teto diário e o freio de emergência precisam saber entre uma rodada e outra.
- `source_runs.dry_run` (Fase 2): rodada de teste; conta no teto diário, não grava anúncios.
- `listings.publicado_em` e `listings.rodadas_ausente` (Fase 2): para desativar só quem deveria ter aparecido (ADR 0003).
- `alerts.listing_id`, `criado_em` e `erro` (Fase 3), e um índice único parcial `alerts(cluster_id) WHERE tipo='novo'`: no máximo um alerta de anúncio novo por imóvel.

## Endpoints

| Método | Rota | Estado |
| --- | --- | --- |
| GET | `/health` | Status por portal (`ultima_rodada`, `suspenso_ate`, `requisicoes_hoje`) e do `ouvinte_cliques`. Sem token |
| POST | `/runs` | Corpo opcional `{"sites": ["zap"]}`. Coleta, filtra, enfileira e avisa bloqueio no Telegram. 409 se já houver rodada |
| POST | `/alerts/send` | Corpo opcional `{"limite": 20}`. Envia a fila. 503 se o Telegram não está no `.env` |
| GET | `/alerts/pending` | Fila com texto, fotos e teclado prontos (para conferir) |
| POST | `/alerts/{id}/sent` | `{"telegram_message_id": N}`: marca envio feito por fora |
| POST | `/feedback` | Update do Telegram ou `{"cluster_id": N, "acao": "interessa"\|"descartado"}` |
| demais | `/listings/...`, `/pipeline`, `/reports/weekly` | Fases 5 a 7 |

Com `IMOVELSPY_API_TOKEN` no `.env`, toda rota menos `/health` exige o header `X-Imovelspy-Token`. O serviço escuta em `127.0.0.1`; o n8n (Docker Desktop) alcança em `http://host.docker.internal:8787`.

## Coletor do ZAP

`GET https://glue-api.zapimoveis.com.br/v2/listings` com `impersonate="chrome"` e headers `x-domain: .zapimoveis.com.br`, `origin` e `referer` do site. Parâmetros: `business=SALE`, `listingType=USED`, `unitTypes=APARTMENT`, `usageTypes=RESIDENTIAL`, cidade/estado/`addressLocationId`, `priceMax`, `bedrooms=2,3,4`, `sort=MOST_RECENT`, `size=24`, `from=pagina*24`. Anúncios em `search.result.listings`; os destaques (`superPremium`) são ignorados.

## Configuração (`config/busca.yaml`)

Seções: `cidade`, `negocio`, `tipo`, `filtros`, `bairros`, `coleta`. Campo desconhecido é erro (evita erro de digitação passar calado). Validações extras: intervalo de pausa com mínimo ≤ máximo, no máximo 4 rodadas por dia, portal sem repetição.
