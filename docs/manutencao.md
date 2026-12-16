# Manutenção (runbook)

Uma entrada por problema, no formato **Sintoma → Diagnóstico → Correção**. As entradas que dependem de fases futuras (Telegram, LLM, backup) entram quando essas fases existirem.

Consulta útil para quase tudo:

```bash
uv run python -c "import sqlite3; c=sqlite3.connect('data/apto.db'); [print(r) for r in c.execute('SELECT id, portal, inicio, itens, novos, requisicoes, carga_inicial, dry_run, bloqueio, erro FROM source_runs ORDER BY id DESC LIMIT 10')]"
```

Ou `curl http://127.0.0.1:8787/health` com o serviço no ar.

---

## Campo novo ou renomeado no JSON do portal

**Sintoma.** Um campo passa a vir vazio em todos os anúncios novos (ex.: `area_m2` ou `bairro` nulos), ou a rodada grava `erro="schema"` em `source_runs`.

**Diagnóstico.**
1. Erro `schema` com `itens=0`: o caminho da lista mudou (no ZAP, `search.result.listings`).
2. Erro `schema` com itens: mais da metade dos anúncios não tem id, URL ou preço.
3. Sem erro, mas um campo nulo: só aquele campo mudou de nome. Confira com:
   ```sql
   SELECT COUNT(*), COUNT(area_m2), COUNT(bairro), COUNT(preco) FROM listings
   WHERE portal='zap' AND first_seen > '2026-12-20';
   ```
4. Pegue uma resposta nova (uma requisição, não grava nada):
   ```bash
   uv run imovelspy scrape --site zap --dry-run --salvar-resposta scripts/_saida/zap_api__curl_cffi.json
   ```
   Abra o arquivo e ache o campo no novo lugar ou com o novo nome.

**Correção.**
1. Em `src/imovelspy/sites/zap.py`, acrescente o nome novo à leitura, **sem tirar o antigo**. Por exemplo, `_primeiro(item, "usableAreas", "usableArea", "NOVO_NOME")`. Se o caminho da lista mudou, ajuste `extrair_listings`.
2. Atualize a fixture (entrada abaixo) e acrescente em `tests/test_zap.py` um caso com o formato novo.
3. `uv run pytest`, e depois `uv run imovelspy scrape --site zap --dry-run` para conferir a tabela.
4. Anote em `docs/story.md` (nota datada na fase atual).

---

## Como atualizar a fixture de um portal

**Quando.** O portal mudou o formato, ou a fixture ficou velha demais para representar a resposta atual.

**Passos.**
1. Uma requisição real, sem gravar anúncios:
   ```bash
   uv run imovelspy scrape --site zap --dry-run --salvar-resposta scripts/_saida/zap_api__curl_cffi.json
   ```
   `scripts/_saida/` está no `.gitignore`: a resposta crua tem nome, telefone e CRECI de corretor e **nunca** vai para o git.
2. Gere as fixtures limpas:
   ```bash
   python -X utf8 scripts/limpar_fixture.py
   ```
   O script apaga telefones, CRECI, nomes de anunciante e e-mails, e troca a descrição por um texto fixo. No fim, ele confere se algum valor pessoal da resposta crua sobrou na fixture. Se sobrou, falha e não grava. Ele regenera todos os portais que tiverem resposta crua em `scripts/_saida/`.
3. Confira à mão: `grep -i "creci\|whats\|9[0-9]\{4\}-\?[0-9]\{4\}" tests/fixtures/zap/busca_fortaleza.json` não pode achar nada.
4. `uv run pytest`. Os testes de normalização campo a campo (`test_normalizacao_campo_a_campo`) usam um anúncio específico da fixture antiga. Com fixture nova, troque o id e os valores esperados por um anúncio da nova resposta, conferindo cada campo no JSON.
5. Commit: `Atualiza fixture do ZAP`.

---

## Portal devolveu 403, 429 ou captcha

**Sintoma.** `source_runs.bloqueio` preenchido (`403`, `429` ou `captcha`); `/health` mostra `suspenso_ate`; `scrape` diz "suspenso até ...".

**Diagnóstico.** O freio de emergência funcionou: o portal fica suspenso por 24 h (`coleta.suspensao_bloqueio_h`), sem nenhuma nova tentativa.

**Correção.**
1. **Não** tente contornar (trocar headers, proxy, rodar de novo em seguida). O IP de casa é o que faz o projeto funcionar.
2. Espere a suspensão passar. A próxima rodada agendada volta sozinha.
3. Se repetir em dias seguidos, reduza a frequência (`coleta.horarios`, `paginas_por_rodada_max`) e registre em `docs/story.md`.
4. Falso positivo de captcha (página normal com a palavra "captcha"): confira os marcadores em `MARCADORES_CAPTCHA` (`http.py`) contra a resposta salva e ajuste com cuidado. O teste `test_fixtures_reais_nao_parecem_captcha` protege contra isso.

---

## Teto diário atingido

**Sintoma.** `source_runs.erro = "teto_diario"`.

**Diagnóstico.** O portal já recebeu 25 requisições hoje, fora da carga inicial. Rodadas manuais e `--dry-run` também contam.

**Correção.** Nada a fazer: volta no dia seguinte. Se acontecer todo dia, alguma coisa está rodando mais do que 4 vezes. Confira o agendador.

---

## Bot não responde aos botões

**Sintoma.** Você clica ⭐ ou 👎 e a mensagem não muda (o botão fica "carregando").

**Diagnóstico.**
1. O `imovelspy serve` está no ar? `curl http://127.0.0.1:8787/health` e veja `ouvinte_cliques.ligado`.
2. `ligado: false` com o serviço no ar: o `.env` não tem `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID`, ou o token foi recusado (401). O log do `serve` diz qual.
3. Log com `telegram 409`: há outro `serve` rodando, ou alguém registrou um webhook no bot. Para conferir o webhook:
   ```bash
   uv run python -c "from imovelspy.config import carregar_env; carregar_env(); from imovelspy.telegram import Telegram; print(Telegram.do_env().chamar('getWebhookInfo'))"
   ```
4. Log com `clique: {'ok': False, 'ignorado': 'chat desconhecido'}`: o `TELEGRAM_CHAT_ID` do `.env` não é o da conversa.

**Correção.** Suba o serviço, ou pare o `serve` duplicado. Se houver webhook, apague com `Telegram.do_env().chamar('deleteWebhook')`. Se o chat estiver errado, corrija o `TELEGRAM_CHAT_ID`. Cliques feitos nas últimas 24 h são processados quando o ouvinte volta.

---

## Alertas não chegam

**Diagnóstico.**
1. Há fila? `curl http://127.0.0.1:8787/alerts/pending` (veja o campo `erro` de cada item).
2. `alerts.erro` com `401`: token errado no `.env`. Com `403`: você bloqueou o bot. Com `400 chat not found`: `TELEGRAM_CHAT_ID` errado.
3. Fila vazia: o filtro reprovou tudo. Rode `uv run imovelspy run` e veja `novos`/`passaram`. É normal que poucos passem: na Fase 3, 36 de 211.

**Correção.** Corrija o `.env` e rode `uv run imovelspy alerts send`. O que falhou continua pendente e é reenviado.

---

## O serviço `imovelspy serve` não sobe

**Diagnóstico.**
- "address already in use": outra instância está rodando, ou a porta 8787 está ocupada. Troque `IMOVELSPY_PORT` no `.env` ou pare o outro processo.
- Erro de config: `uv run imovelspy scrape --site zap --dry-run` mostra o campo inválido do `busca.yaml`.
- `ModuleNotFoundError`: rode `uv sync`.
