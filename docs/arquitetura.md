# Arquitetura (estado atual)

Este arquivo descreve o que **existe hoje**. O plano completo está em `plano/01-arquitetura.md`.

Situação após a Fase 1: o pacote `imovelspy` tem config, banco, sessão HTTP, interface de coletor, CLI e API com `/health`. Ainda não há coletor real, pipeline, Telegram nem n8n.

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
| `src/imovelspy/sites/base.py` | Classe abstrata `Site` (`name`, `search`, `normalize`) |
| `src/imovelspy/sites/__init__.py` | Registro `SITES` (vazio até a Fase 2) |
| `src/imovelspy/store/db.py` | Conexão SQLite e migrações numeradas |
| `src/imovelspy/store/migrations/` | `0001_init.sql`: todas as tabelas |
| `src/imovelspy/store/repo.py` | `source_runs`: gravar rodada, requisições do dia, suspensão |
| `src/imovelspy/api.py` | `create_app()` com `/health` |
| `src/imovelspy/cli.py` | Comando `imovelspy` |

## Banco (SQLite, `data/apto.db`)

Tabelas criadas em `0001_init.sql`: `listings`, `clusters`, `price_history`, `bairro_stats`, `scores`, `alerts`, `user_status`, `feedback_events`, `source_runs`, mais `schema_migrations` (controle de migração).

Convenções:
- Datas em texto ISO 8601 com fuso (`2026-12-15T13:00:00+00:00`).
- Booleanos em `INTEGER` 0/1. Listas (`fotos`, `motivos`, `riscos`) em texto JSON.
- `listings.id` = `"<portal>:<id_portal>"`. `anunciante_tipo` só aceita `imobiliaria`, `particular` ou `desconhecido` (CHECK no banco).

`source_runs` tem três colunas além do plano: `requisicoes`, `carga_inicial` e `bloqueio`. Elas guardam o que o teto diário e o freio de emergência precisam saber entre uma rodada e outra (ver `docs/story.md`, Fase 1).

## Endpoints

| Método | Rota | Estado |
| --- | --- | --- |
| GET | `/health` | Pronto. Devolve `status`, `versao`, `db_existe`, `erro_config` e, por portal, `ultima_rodada`, `suspenso_ate`, `requisicoes_hoje` |
| demais | `/runs`, `/alerts/...`, `/feedback`, ... | Fases 3 a 7 |

## Configuração (`config/busca.yaml`)

Seções: `cidade`, `negocio`, `tipo`, `filtros`, `bairros`, `coleta`. Campo desconhecido é erro (evita erro de digitação passar calado). Validações extras: intervalo de pausa com mínimo ≤ máximo, no máximo 4 rodadas por dia, portal sem repetição.
