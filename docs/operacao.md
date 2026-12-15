# Operação

Como instalar, subir, parar, atualizar e fazer backup do Apto Hunter no PC.

## Requisitos

- Windows, Linux ou macOS com [uv](https://docs.astral.sh/uv/) instalado. O `uv` baixa o Python certo (3.11+) sozinho.
- Git.

## Instalar

```bash
git clone https://github.com/ItalloSavio/apto_search.git apto-hunter
cd apto-hunter
uv sync                 # cria .venv e instala dependências (inclui pytest e ruff)
cp .env.example .env    # depois preencha os valores (Telegram e LLM a partir da Fase 3/6)
uv run imovelspy db init
```

`db init` cria `data/apto.db` e aplica as migrações. Pode rodar de novo a qualquer momento: só aplica o que faltar.

## Subir o serviço

```bash
uv run imovelspy serve            # http://127.0.0.1:8787
```

- A porta vem de `IMOVELSPY_PORT` no `.env` (padrão 8787), ou de `--port`.
- Escuta só em `127.0.0.1`: o n8n roda na mesma máquina. Se o n8n estiver em Docker, ele precisa alcançar o host (`host.docker.internal`); nesse caso suba com `--host 0.0.0.0` e não exponha a porta para fora do PC.
- Conferir: `curl http://127.0.0.1:8787/health` devolve `"status": "ok"` e o estado de cada portal.

## Parar

`Ctrl+C` no terminal do `serve`.

## Comandos

| Comando | O que faz |
| --- | --- |
| `uv run imovelspy db init` | Cria/atualiza o banco |
| `uv run imovelspy serve` | Sobe a API para o n8n |
| `uv run imovelspy scrape --site zap --dry-run` | Mostra o que seria buscado, sem requisição |
| `uv run imovelspy scrape --site zap` | Coleta um portal (a partir da Fase 2) |
| `uv run imovelspy run` | Coleta todos os portais + pipeline (a partir da Fase 3) |

## Configuração

- Filtros e limites de coleta: `config/busca.yaml`. O arquivo é validado ao carregar; um valor errado faz o comando parar com a mensagem do campo. O `/health` mostra `"status": "erro"` e `erro_config` nesse caso.
- Segredos: `.env` (nunca vai para o git). Lista completa em `.env.example`.
- Variáveis opcionais: `IMOVELSPY_DB` (caminho do banco) e `IMOVELSPY_CONFIG` (caminho do busca.yaml).

## Atualizar

```bash
git pull
uv sync
uv run imovelspy db init   # aplica migrações novas, se houver
```

## Testes

```bash
uv run pytest
uv run ruff check
```

Os testes rodam offline: nenhum faz requisição a portal.

## Backup

O estado todo está em `data/apto.db`. Com o serviço parado, copie o arquivo:

```bash
cp data/apto.db "backup/apto-$(date +%F).db"
```

(Rotina automática de backup: Fase 8.)
