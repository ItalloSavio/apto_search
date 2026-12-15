# 01 — Arquitetura

## Visão geral

```
n8n [Casa] Agendador (8h, 12h, 16h, 20h)
   │  POST /runs
   ▼
imovelspy serve (FastAPI em localhost:8787)
   ├─ coletores (zap, vivareal, olx, quintoandar)  → anúncios brutos
   ├─ normalizador                                 → Listing (pydantic)
   ├─ deduplicador                                 → cluster_id
   ├─ filtros (config/busca.yaml)                  → passa / não passa
   ├─ histórico de preço + estatística de bairro
   ├─ LLM: nota + sinais de risco                  → só para novos que passaram
   └─ fila de alertas                              → GET /alerts/pending
   │
   ▼
n8n [Casa] Enviar alertas → Telegram (bot próprio)
n8n [Casa] Callbacks do Telegram → POST /feedback
n8n [Casa] Comandos (/pipeline, /historico, ...) → GET no serviço → resposta
n8n [Casa] Resumo semanal (domingo 20h) → GET /reports/weekly
```

Princípio: **o n8n não tem regra de negócio.** Ele agenda, chama o serviço, fala com o Telegram. Tudo que decide (filtro, nota, deduplicação, estatística) está no Python, com teste.

## Estrutura do repositório

```
apto-hunter/
├─ CLAUDE.md
├─ README.md
├─ trabalhos-futuros.md
├─ plano/                      # este plano (não editar durante as fases, só em revisão)
├─ docs/                       # documentação viva (ver plano/03-guia-pasta-docs.md)
├─ config/
│  ├─ busca.yaml               # filtros, bairros, raio, horários
│  └─ bairros.geojson          # centroides dos bairros (fase 3)
├─ src/imovelspy/
│  ├─ __init__.py              # scrape_listings(sites=[...], busca=...) -> list[Listing]
│  ├─ models.py                # Listing, PriceSnapshot, FeedbackEvent, ...
│  ├─ http.py                  # sessão curl_cffi, pausas, retry, user-agent
│  ├─ sites/
│  │  ├─ base.py               # classe Site: search(busca) -> list[RawListing]; normalize(raw) -> Listing
│  │  ├─ zap.py                # ZAP e VivaReal (mesmo backend, parâmetro portal)
│  │  ├─ olx.py
│  │  └─ quintoandar.py
│  ├─ pipeline/
│  │  ├─ filters.py
│  │  ├─ dedupe.py
│  │  ├─ geo.py                # haversine, bairro mais próximo
│  │  ├─ pricing.py            # histórico, mediana m², tempo no mercado
│  │  └─ scoring.py            # LLM: nota + riscos
│  ├─ store/
│  │  ├─ db.py                 # SQLite + migrações simples
│  │  └─ repo.py
│  ├─ api.py                   # FastAPI
│  └─ cli.py                   # imovelspy scrape | run | serve | report
├─ n8n/                        # workflows exportados em JSON, versionados
├─ prompts/                    # prompts do LLM, versionados
├─ tests/
│  ├─ fixtures/<portal>/       # respostas reais limpas
│  └─ ...
├─ data/                       # apto.db (fora do git)
├─ .env.example
└─ pyproject.toml
```

## Modelo de dados (SQLite)

| Tabela | Campos principais | Observação |
| --- | --- | --- |
| `listings` | `id` (`<portal>:<id_portal>`), `portal`, `url`, `titulo`, `bairro`, `bairro_norm`, `lat`, `lon`, `preco`, `condominio`, `iptu`, `area_m2`, `quartos`, `banheiros`, `vagas`, `elevador`, `descricao`, `fotos` (JSON), `anunciante_tipo`, `first_seen`, `last_seen`, `ativo`, `cluster_id` | Sem dado pessoal de anunciante |
| `clusters` | `id`, `listing_principal`, `criado_em` | Um imóvel físico anunciado em vários portais |
| `price_history` | `listing_id`, `preco`, `visto_em` | Uma linha por mudança de preço |
| `bairro_stats` | `bairro_norm`, `mediana_m2`, `n`, `calculado_em` | Recalculado 1x por dia |
| `scores` | `cluster_id`, `nota`, `motivos` (JSON), `riscos` (JSON), `modelo`, `prompt_versao`, `criado_em` | |
| `alerts` | `cluster_id`, `tipo` (novo, queda_preco), `telegram_message_id`, `enviado_em` | Evita alerta duplicado |
| `user_status` | `cluster_id`, `status`, `atualizado_em` | Estado atual (ver 02-telegram-feedback.md) |
| `feedback_events` | `id`, `cluster_id`, `de`, `para`, `motivo`, `nota_visita`, `texto`, `criado_em` | Histórico completo, nunca apagado |
| `source_runs` | `id`, `portal`, `inicio`, `fim`, `itens`, `novos`, `erro` | Base do alarme de fonte quebrada |

## Endpoints do serviço

| Método | Rota | Uso |
| --- | --- | --- |
| POST | `/runs` | Roda coleta + pipeline. Corpo opcional: `{"sites": [...]}` |
| GET | `/alerts/pending` | Alertas prontos para enviar (n8n envia e confirma) |
| POST | `/alerts/{id}/sent` | Guarda `telegram_message_id` |
| POST | `/feedback` | Evento de botão ou texto vindo do Telegram |
| GET | `/listings/{cluster_id}` | Detalhe + histórico de preço + eventos |
| GET | `/pipeline` | Contagem por status |
| GET | `/reports/weekly` | Texto pronto do resumo semanal |
| GET | `/health` | Status de cada fonte (última rodada, itens, erro) |

## Deduplicação (fase 4)

Dois anúncios são o mesmo imóvel quando: mesmo `bairro_norm`, área com diferença ≤ 3 m², mesmos quartos, e preço com diferença ≤ 5%. Se ambos têm coordenada, distância ≤ 150 m substitui a regra de bairro. Ver Fredy (`orangecoding/fredy`) para referência.
