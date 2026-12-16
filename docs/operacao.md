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
| `uv run imovelspy scrape --site zap --dry-run` | Busca 1 página e mostra a tabela, sem gravar anúncios (conta no teto diário) |
| `uv run imovelspy scrape --site zap --dry-run --salvar-resposta ARQ` | Idem, e grava a resposta crua (para renovar fixture; nunca versionar) |
| `uv run imovelspy scrape --site zap` | Rodada completa em um portal: grava anúncios e `source_runs`. A 1ª vez é a carga inicial |
| `uv run imovelspy run` | Rodada completa (o mesmo que `POST /runs`): coleta, filtro e fila de alertas |
| `uv run imovelspy alerts backfill` | Põe na fila os anúncios ativos que passam no filtro e nunca foram alertados (use ao mudar filtros) |
| `uv run imovelspy alerts send [--limite 20]` | Envia a fila para o Telegram |
| `uv run imovelspy telegram chat-id` | Descobre o chat id pelo `/start` e grava no `.env` (só antes de ativar o `[Casa] Callbacks`) |

No Windows, se a tabela quebrar com erro de encoding, rode com `PYTHONIOENCODING=utf-8`.

## Telegram (bot próprio)

1. No Telegram, fale com **@BotFather**, `/newbot`, nome `Apto Hunter`, username terminado em `bot`. Copie o token. **Não reaproveite o bot do Job Hunter.**
2. No `.env`: `TELEGRAM_BOT_TOKEN=<token>`.
3. Mande `/start` para o bot novo e rode `uv run imovelspy telegram chat-id`. Ele grava `TELEGRAM_CHAT_ID` no `.env`. Isso precisa ser feito **antes** de ativar o workflow `[Casa] Callbacks`: depois disso, o webhook do n8n desliga o `getUpdates`.
4. Teste: `uv run imovelspy alerts send --limite 1`.

## n8n: importar os workflows

O n8n é o mesmo do Job Hunter (Docker, `http://localhost:5678`), mas os workflows e a credencial do Apto Hunter são separados: prefixo `[Casa]`, tag `casa`. Não altere nenhum workflow sem esse prefixo.

1. **Credencial:** no n8n, *Credentials* → *Add credential* → **Telegram API**. Nome: `[Casa] Telegram Apto Hunter`. *Access Token*: o mesmo token do `.env`. Salve (o teste deve passar).
2. **Importar:** *Workflows* → *Add workflow* → menu `⋯` → *Import from File*. Importe, um de cada vez:
   - `n8n/casa-agendador.json`
   - `n8n/casa-enviar-alertas.json`
   - `n8n/casa-callbacks.json`
   Salve cada um depois de importar. Se a tag `casa` não vier, acrescente à mão.
3. **Ligar a credencial:** no `[Casa] Callbacks`, abra o nó *Clique no botão* e escolha a credencial `[Casa] Telegram Apto Hunter`. Os outros dois workflows não usam credencial.
4. **Subir o serviço** antes de ativar: `uv run imovelspy serve`. Os workflows chamam `http://host.docker.internal:8787`.
5. **Ativar** os três (chave *Active* no topo). Ao ativar o `[Casa] Callbacks`, o n8n registra o webhook do bot no Telegram.
6. **Testar:** clique ⭐ num alerta. A mensagem deve ganhar a linha "Status: ⭐ Interessa". No n8n, *Executions* do `[Casa] Callbacks` mostra a chamada.

Se usar `IMOVELSPY_API_TOKEN`, acrescente em cada nó HTTP o header `X-Imovelspy-Token` com o valor.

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
