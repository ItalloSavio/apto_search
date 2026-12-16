# História do Apto Hunter

A narrativa de construção, fase por fase, para quem for manter ou reimplementar o projeto na mão. Seções antigas não são reescritas: correções entram como nota datada na fase atual.

## Fase 0 — Prova de acesso (15/12/2026)

### O que foi construído

Um script isolado, `scripts/prova_acesso.py`, que faz uma busca em cada portal a partir do PC do usuário e registra o que voltou. Também há `scripts/limpar_fixture.py`, que transforma as respostas brutas em fixtures sem dado pessoal, e o ADR `docs/decisoes/0001-prova-de-acesso.md` com a tabela de resultados. Nenhum código do pacote `imovelspy` foi escrito ainda: essa é a Fase 1.

Resultado em uma linha: ZAP (glue-api) e OLX funcionam; o VivaReal é o mesmo inventário do ZAP; o QuintoAndar não atende Fortaleza.

### Como funciona por dentro

**`prova_acesso.py`** é um script `uv` com dependências declaradas no próprio arquivo (bloco `# /// script`). Assim ele roda sem `pyproject.toml`, que ainda não existe:

```python
# /// script
# dependencies = ["curl_cffi>=0.7", "requests>=2.31"]
# ///
```

Ele tem uma lista `ALVOS`, um dicionário por requisição com nome, portal, URL e headers. O laço principal percorre os alvos com `curl_cffi` e depois repete só as páginas HTML com `requests` puro, sempre com `time.sleep(5)` entre uma e outra. Cada resposta é salva crua em `scripts/_saida/` e passa por `analisar()`, que:

1. decide o formato: JSON, `__NEXT_DATA__` ou HTML;
2. no caso de JSON, acha "a maior lista de objetos" (`maior_lista_de_dicts`), que é uma heurística para encontrar a lista de anúncios sem conhecer o schema;
3. procura nomes de campo conhecidos (preço, área, quartos…) nas chaves dessa lista.

A heurística serviu para a triagem, mas enganou no QuintoAndar: a "maior lista" era a de cidades atendidas (87 itens), não de anúncios. **Lição: a análise automática aponta onde olhar, e a conclusão vem da leitura manual do JSON.** Por isso cada portal foi examinado depois com trechos de Python, cujos resultados estão no ADR.

A chamada à glue-api que funcionou:

```python
from curl_cffi import requests as creq

params = {
    "business": "SALE", "listingType": "USED", "unitTypes": "APARTMENT",
    "usageTypes": "RESIDENTIAL", "addressCity": "Fortaleza", "addressState": "Ceará",
    "addressLocationId": "BR>Ceara>NULL>Fortaleza", "priceMax": "500000",
    "bedrooms": "2,3,4", "sort": "MOST_RECENT", "categoryPage": "RESULT",
    "size": "30", "from": "0", "portal": "ZAP",
}
headers = {"x-domain": ".zapimoveis.com.br", "origin": "https://www.zapimoveis.com.br",
           "referer": "https://www.zapimoveis.com.br/"}
resp = creq.get("https://glue-api.zapimoveis.com.br/v2/listings", params=params,
                headers=headers, impersonate="chrome")
anuncios = resp.json()["search"]["result"]["listings"]  # cada item: listing, account, medias, link
```

**Na OLX**, os anúncios estão no payload do React Server Components. O HTML tem um `<script>self.__next_f.push([1,"..."])</script>`, cuja string é um texto JSON escapado. Para ler:

```python
chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', html, re.S)
raw = "".join(json.loads('"' + c + '"') for c in chunks)   # desfaz o escape
i = raw.find('"ads":') + len('"ads":')
ads, _ = json.JSONDecoder().raw_decode(raw[i:])           # lê só o array, ignora o resto
```

O `raw_decode` é o truque: ele lê um valor JSON a partir de uma posição e para no fim dele, sem exigir que o resto da string seja JSON válido.

**`limpar_fixture.py`** limpa as respostas em três camadas:

1. **Chaves conhecidas:** remove o valor de `phones`, `whatsappNumber`, `licenseNumber` (CRECI), `transactionalSellerName` etc., e o `name` dentro de objetos de anunciante (`account`, `accountLink`).
2. **Regex:** telefone, CRECI e e-mail em qualquer texto.
3. **Texto livre:** a `description` é **trocada inteira** por um texto fixo; títulos são cortados no primeiro marcador de contato.

No fim, uma **conferência**: todo valor pessoal encontrado na resposta bruta é procurado na fixture final, e se algum aparecer o script falha. Depois disso fiz uma busca independente com `grep`, procurando nomes e números que eu tinha visto nas respostas.

### Decisões e alternativas descartadas

- **Sem navegador.** O plano sugeria descobrir os headers no DevTools. O Playwright desta máquina não tem o Chrome instalado, e não instalei navegador sem perguntar. Usei os headers lógicos do portal (`x-domain`, `origin`, `referer`) e deixei a própria resposta provar que os filtros funcionaram: preço, quartos e ordem conferidos item a item.
- **Página HTML e API no ZAP/VivaReal.** Fiz duas requisições por portal em vez de uma, para descobrir se a página pública traria os dados embutidos, como alternativa à API. Não traz `__NEXT_DATA__`, e a API funcionou, então a página não foi analisada a fundo.
- **Ler o JSON `ads` da OLX em vez dos cards HTML.** Os cards têm os dados (via `aria-label`), mas o JSON é estruturado, tem mais campos (`oldPrice`, `professionalAd`, `locationDetails`, `date`) e quebra menos com mudança visual.
- **Não guardar a descrição nas fixtures.** Tentei cortar a descrição no primeiro marcador de contato ("corretora", "whats"…), mas o nome vinha **antes** do marcador ("Fulana de Tal – Corretora de Imóveis"). Nome próprio não se detecta com regex de forma confiável. Os testes que precisarem de descrição (Fase 6) vão usar texto sintético.
- **Fixture do QuintoAndar é um recorte.** O portal não tem anúncios aqui. Guardei só o pedaço do estado que prova isso (`busca_fortaleza_sem_resultados.json`, 4 KB), e não a página de 1 MB.

### O que deu errado e como resolvi

- **O Chrome do Playwright não estava instalado.** Contornei com a abordagem acima.
- **`requests` puro tomou 403** no ZAP, no VivaReal e na OLX. Era esperado, e confirma o motivo de usar `curl_cffi`. Uma das requisições do ZAP demorou 42 s até o 403, provavelmente um desafio do WAF.
- **A heurística da "maior lista" errou no QuintoAndar**, como explicado acima.
- **Vazamento de nome na primeira versão do limpador:** a descrição de um destaque do ZAP trazia o nome da corretora, e o regex de CRECI deixou sobrar o final do número (`12.828` virou `[removido].828`, porque não aceitava ponto). Corrigi o regex e passei a substituir a descrição inteira.
- **Falso positivo na conferência:** checar todo "Nome Capitalizado" acusava "Edilson Brasil Soares" (uma avenida) e "Minha Casa Minha Vida". A conferência passou a olhar só os nomes até 60 caracteres antes de um marcador de contato.
- **O console do Windows (cp1252) quebrava com emoji** nas descrições. A solução foi rodar o Python com `-X utf8` / `PYTHONIOENCODING=utf-8`.

### Se fosse fazer na mão

1. Instalar o `uv`. Criar `scripts/prova_acesso.py` com o bloco `# /// script` declarando `curl_cffi` e `requests`.
2. Para o ZAP: chamar `https://glue-api.zapimoveis.com.br/v2/listings` com os parâmetros e headers do trecho acima, usando `impersonate="chrome"`. Conferir em `search.result.listings` se preço, quartos e ordem de `createdAt` batem com o pedido.
3. Repetir com `portal=VIVAREAL` e `x-domain: .vivareal.com.br`, e comparar os `listing.id` (vão ser os mesmos).
4. Para a OLX: baixar `https://www.olx.com.br/imoveis/venda/apartamentos/estado-ce/fortaleza-e-regiao/fortaleza?pe=500000&ros=2&sf=1` e extrair o array `ads` do payload `self.__next_f.push`, como no trecho acima.
5. Para o QuintoAndar: baixar `https://www.quintoandar.com.br/comprar/imovel/fortaleza-ce-brasil/apartamento/de-0-a-500000-venda/2-quartos`, ler o `__NEXT_DATA__` e olhar `props.pageProps.initialState.search.visibleHouses.total` e `supportedCities`.
6. Repetir as páginas com `requests` puro e anotar os status.
7. Esperar pelo menos 5 s entre requisições. Se vier 403, 429 ou captcha, anotar e não repetir.
8. Gerar as fixtures limpas (`limpar_fixture.py`) e conferir com `grep` que nenhum nome, telefone ou CRECI visto na resposta bruta sobrou.

### Como testar

```bash
uv run scripts/prova_acesso.py        # ~1 min; imprime status/formato/itens por alvo
python -X utf8 scripts/limpar_fixture.py   # gera tests/fixtures/*; falha se sobrar dado pessoal
```

Resultado esperado: 200 em todos os alvos com `curl_cffi`; 403 em ZAP, VivaReal e OLX com `requests`; e quatro linhas `[portal] ok` no limpador.

Atenção: `prova_acesso.py` faz requisições reais. Não rode em laço nem várias vezes seguidas.

### Pendências

- **Decisões do usuário:** coletar o VivaReal à parte ou não; tirar o QuintoAndar do escopo; quantidade de páginas por rodada (ver abaixo). *Resolvidas: ver a nota de 15/12/2026 no fim desta seção.*
- **Páginas por rodada.** A regra atual (CLAUDE.md) é 1 página, ou 2 se a primeira vier toda nova. O usuário perguntou sobre 10. Os dados da prova: uma página do ZAP cobre ~11 h de anúncios novos e uma da OLX ~3,3 h. Proposta para discutir:
  - rodadas normais: paginar **até achar um anúncio já visto**, com teto de 5 páginas (isso resolve a noite, de 20h às 8h, na OLX);
  - **carga inicial** única, de até 10 páginas por portal, para popular o banco e começar a mediana de bairro.
  Nada disso foi aplicado: mexe numa regra do `CLAUDE.md`.
- O tipo de anunciante "particular" no ZAP ainda não tem regra (todo anúncio vem com `account`). Investigar na Fase 2.
- A descrição não vem na busca de nenhum portal (impacta a Fase 6).
- O n8n não respondia em `localhost:5678` (o Docker estava desligado). Testar de novo antes da Fase 3.

### Nota de 15/12/2026: decisões pendentes resolvidas

O usuário decidiu (registrado em `docs/decisoes/0002-escopo-de-portais-e-paginacao.md`):

- **Portais: só ZAP e OLX.** O VivaReal não é coletado à parte (mesmo inventário do ZAP). A OLX fica pelos anúncios de particulares. O QuintoAndar sai do escopo.
- **Paginação com margem de segurança:** até achar anúncio já visto (teto de 5 páginas), carga inicial de até 10, pausas de 3–8 s entre páginas e 10–20 s entre portais, teto de 25 requisições por portal por dia, e suspensão de 24 h ao primeiro 403/429/captcha.

Arquivos ajustados: `CLAUDE.md` (regra de coleta), `README.md`, `plano/00`, `plano/01`, fases 1, 2, 3 e 4 (as fases 2 e 4 foram renomeadas para `fase-02-coletor-zap.md` e `fase-04-olx-dedupe.md`).


## Fase 1 — Fundação (15/12/2026)

### O que foi construído

O pacote `imovelspy`, instalável com `uv`, com tudo o que os coletores vão precisar: config validada (`config/busca.yaml`), modelos (`Listing`, `SourceRun`, `BuscaConfig`), banco SQLite com migrações e todas as tabelas do plano, sessão HTTP "educada" (`http.py`), interface `Site`, CLI (`imovelspy scrape | run | serve | db init`) e API com `/health`. Ainda não há coletor real: `scrape` e `run` avisam que os coletores não existem. O repositório também foi ligado ao GitHub (`ItalloSavio/apto_search`).

### Como funciona por dentro

**Layout `src/`.** O código mora em `src/imovelspy/`, e o `pyproject.toml` declara o pacote e o comando:

```toml
[project.scripts]
imovelspy = "imovelspy.cli:app"
```

O `uv sync` instala o pacote em modo editável no `.venv`, e `uv run imovelspy ...` chama a função `app` do Typer. O layout `src/` evita um erro clássico: os testes importarem a pasta local em vez do pacote instalado.

**Config.** `config.carregar_busca()` lê o YAML com `yaml.safe_load` e passa o dicionário para `BuscaConfig.model_validate`. Todo modelo de config herda de uma base com `extra="forbid"`, então um campo com erro de digitação (`preco_maxx`) é erro, e não um campo ignorado em silêncio. Validações que não cabem em tipo vão em validadores:

```python
@field_validator("pausa_entre_paginas_s", "pausa_entre_portais_s")
@classmethod
def _intervalo_valido(cls, v):
    minimo, maximo = v
    if minimo < 0 or minimo > maximo:
        raise ValueError(f"intervalo de pausa inválido: {v}")
    return v
```

`rodadas_por_dia_max` tem `le=4`: a regra "no máximo 4 rodadas por dia" do `CLAUDE.md` não pode ser afrouxada só editando o YAML.

**Banco e migrações.** `store/db.py` procura arquivos `NNNN_nome.sql` dentro de `store/migrations/` (com `importlib.resources`, para funcionar também com o pacote instalado) e aplica, em ordem, os que não estão na tabela `schema_migrations`. Cada migração roda numa transação junto com o registro dela:

```python
conn.executescript("BEGIN;\n" + sql + "\nINSERT INTO schema_migrations ...;\nCOMMIT;")
```

Se o SQL falhar no meio, nada fica pela metade (rollback) e a migração não é marcada como feita. Para mudar o schema no futuro: criar `0002_...sql`, nunca editar a `0001`.

**Sessão HTTP (`http.py`).** `SessaoPortal` embrulha uma `curl_cffi.requests.Session(impersonate="chrome")` e aplica as regras de coleta em cada `get()`:

1. pausa aleatória entre páginas (a primeira requisição não espera);
2. checa o teto diário antes de cada tentativa (`TetoDiarioAtingido`), exceto na carga inicial;
3. faz a requisição; se for erro de **rede** (`ConnectionError`, `Timeout` do curl_cffi), espera 2 s, 4 s… e tenta de novo, até `retries_rede`;
4. se a resposta for 403, 429 ou tiver cara de captcha, levanta `PortalBloqueou` na hora, sem nova tentativa.

A sessão não lê o banco. Quem cria a sessão passa `requisicoes_hoje` (vindo de `repo.requisicoes_hoje`) e, depois, grava a rodada com o total. Assim `http.py` é testável sem banco e sem rede: os testes injetam uma sessão falsa e uma função `dormir` que só anota as pausas.

**Suspensão.** Não há uma tabela "portais suspensos". A rodada que tomou bloqueio é gravada em `source_runs` com `bloqueio = "403"` (ou `"429"`, `"captcha"`), e `repo.suspenso_ate(conn, portal, 24)` olha o último bloqueio do portal: se foi há menos de 24 h, devolve até quando vale. O histórico do bloqueio e a suspensão são a mesma linha.

**API.** `api.create_app(db, config)` é uma fábrica: os testes criam um app apontando para um banco temporário. `/health` responde sempre 200, com `status: "ok"` ou `"erro"` (config inválida), e o estado de cada portal.

### Decisões e alternativas descartadas

- **Três colunas a mais em `source_runs`: `requisicoes`, `carga_inicial`, `bloqueio`.** O plano lista `id, portal, inicio, fim, itens, novos, erro`, mas o teto diário ("25 requisições por portal por dia fora da carga inicial") e a suspensão de 24 h precisam sobreviver entre rodadas e reinícios do serviço. Guardar em memória perderia a conta. A alternativa era uma tabela de contadores; descartei porque duplicaria a informação que a rodada já tem.
- **`repo.py` já nesta fase, só com `source_runs`.** A fase pede que `PortalBloqueou` "suspenda o portal". Sem gravar em algum lugar, a suspensão não existiria. O resto do `repo.py` vem com as fases seguintes.
- **Detecção de captcha por marcadores no texto** (`captcha`, `challenge-platform`, `attention required`…). Conferi nas respostas da Fase 0: as páginas 403 do Cloudflare têm esses marcadores, e as respostas boas de ZAP e OLX não têm nenhum. Há um teste que garante que as fixtures reais não disparam a detecção, porque um falso positivo suspenderia o portal por 24 h à toa.
- **Retry conta no teto diário.** Cada tentativa é uma requisição de verdade para o portal.
- **5xx não tem retry.** Só erro de rede tem. Um 500 do portal pode ser sinal de proteção e a regra é ser conservador.
- **Sem `python-dotenv`.** `config.carregar_env()` lê `CHAVE=valor` em 20 linhas e nunca sobrescreve variável já definida. Uma dependência a menos.
- **`serve` escuta em `127.0.0.1` por padrão.** O serviço não tem autenticação; só a própria máquina deve alcançá-lo.
- **Migrações dentro do pacote** (`src/imovelspy/store/migrations/`), não na raiz: assim vão junto se o pacote for instalado.
- **`Listing` com `extra="forbid"`** e checagem do formato do `id`. Um coletor que tente passar `telefone` ou `nome` para o modelo quebra no teste (LGPD).
- **Typer com `Annotated`** em vez de `typer.Option(...)` no valor padrão: é o estilo recomendado pelo Typer e não briga com a regra B008 do ruff.

### O que deu errado e como resolvi

- **Ruff reclamou de linhas longas nos scripts da Fase 0** (`scripts/`). São scripts avulsos de regex e URLs; liberei só o E501 para `scripts/*` em vez de reformatá-los.
- **Ruff B008 na CLI** (`typer.Option` como valor padrão). Resolvido com `Annotated`, como acima.
- **Aviso do Starlette** nos testes: o `TestClient` com `httpx` está marcado como obsoleto na versão instalada. É só aviso; anotado em `trabalhos-futuros.md` para revisar quando atualizar dependências.

### Se fosse fazer na mão

1. `uv init` (ou escrever o `pyproject.toml`) com as dependências `curl_cffi`, `pydantic`, `pyyaml`, `fastapi`, `uvicorn`, `typer`, e `pytest`, `ruff`, `httpx` no grupo `dev`. Declarar `[project.scripts] imovelspy = "imovelspy.cli:app"` e o build com `hatchling` apontando para `src/imovelspy`.
2. Criar `src/imovelspy/` com `__init__.py`, `models.py`, `config.py`, `http.py`, `api.py`, `cli.py` e as subpastas `sites/`, `pipeline/`, `store/` (cada uma com `__init__.py`).
3. Escrever `config/busca.yaml` com os valores de `plano/00` e os limites do `CLAUDE.md`, e o `BuscaConfig` em pydantic espelhando cada seção.
4. Escrever `store/migrations/0001_init.sql` com as tabelas de `plano/01` e o `db.py` que aplica migrações pendentes registrando em `schema_migrations`.
5. Escrever `SessaoPortal` em `http.py` com as quatro regras (pausa, teto, retry de rede, bloqueio).
6. Escrever a classe abstrata `Site` em `sites/base.py`.
7. CLI com Typer (`scrape`, `run`, `serve`, subcomando `db init`) e API FastAPI com `/health`.
8. `.env.example` e `.gitignore` (com `data/` e `.env`).
9. Testes em `tests/`: config real e config quebrada, criação do banco, `/health` com e sem banco, regras da sessão HTTP com sessão falsa.

### Como testar

```bash
uv sync
uv run pytest                       # 34 passed
uv run ruff check                   # All checks passed!
uv run imovelspy db init            # lista as 9 tabelas + schema_migrations
uv run imovelspy db init            # "nenhuma (já em dia)"
uv run imovelspy scrape --site zap --dry-run   # mostra o plano de coleta, sem requisição
uv run imovelspy serve              # em outro terminal:
curl http://127.0.0.1:8787/health   # {"status":"ok", ..., "fontes":{"zap":{...},"olx":{...}}}
```

### Pendências

- Coletor do ZAP e paginação "até achar anúncio já visto": Fase 2.
- Quem cria a `SessaoPortal`, grava a `SourceRun` e avisa o Telegram ao bloquear: o orquestrador da rodada (Fases 2 e 3).
- `__init__.scrape_listings(...)` do plano de arquitetura: entra junto com o primeiro coletor.

## Fase 2 — Coletor ZAP (15/12/2026)

### O que foi construído

O primeiro coletor real, `sites/zap.py`, e a rodada de coleta que vale para qualquer portal, `coleta.py`. A rodada aplica a regra de paginação do `CLAUDE.md`: carga inicial de até 10 páginas, rodada normal que para no primeiro anúncio já visto (teto de 5), teto diário e freio de emergência. Ela grava os anúncios em `listings`, desativa os que saíram da busca e registra tudo em `source_runs`. `imovelspy scrape --site zap` faz isso de verdade; com `--dry-run` busca uma página e só mostra a tabela.

A carga inicial real trouxe 210 anúncios (10 páginas, 10 requisições, nenhum inválido, nenhum bloqueio), publicados entre 09/12 e 15/12. 14 deles estão nos bairros-alvo.

### Como funciona por dentro

**Quem faz o quê.** O coletor só sabe falar com o portal; a rodada sabe as regras:

```
cli.scrape ─► coleta.coletar_portal(conn, Zap, busca)
                 ├─ repo.suspenso_ate?          → pula
                 ├─ repo.portal_vazio?          → carga inicial (10) ou normal (5)
                 ├─ SessaoPortal(requisicoes_hoje=repo.requisicoes_hoje(...))
                 ├─ loop de páginas:
                 │    Zap.search(busca, pagina) → lista crua (1 requisição)
                 │    Zap.normalize(raw)        → Listing (ou inválido)
                 │    para se: vazia / achou conhecido / >50% inválido
                 ├─ repo.upsert_listings        → novos
                 ├─ repo.marcar_ausentes        → desativados (ADR 0003)
                 └─ repo.salvar_source_run      → a linha da rodada
```

Para isso a interface `Site` mudou um pouco: `search(busca, pagina)` agora faz **uma** requisição e devolve **uma** página. Na Fase 1 ela era `search(busca)`, sem dizer quem pagina. Paginar dentro de cada coletor repetiria a regra (e os testes dela) em cada portal.

**A requisição.** `Zap.params()` monta os parâmetros da glue-api a partir do `busca.yaml`: negócio, tipo, cidade, preço máximo e quartos. Banheiros e vagas **não** vão, de propósito (`plano/00`):

```python
quartos = ",".join(str(q) for q in range(max(f.quartos_min, 1), 5))   # "2,3,4"
{"business": "SALE", "unitTypes": "APARTMENT", "priceMax": "500000", "bedrooms": quartos,
 "sort": "MOST_RECENT", "size": "24", "from": str(pagina * 24), ...}
```

**Normalização tolerante.** O JSON desses portais muda entre deploys. Cada leitura passa por helpers que nunca quebram:

```python
def _primeiro(d, *nomes):          # tenta os nomes conhecidos, devolve o 1º preenchido
def _escalar(v):                   # [2] -> 2, [] -> None (a glue-api manda listas)
def _num(v):                       # 61, "61", [61], "1.234,5" -> float; lixo -> None
```

Assim, `area_m2=_num(_primeiro(item, "usableAreas", "usableArea", "totalAreas"))`. Se o portal renomear um campo, basta acrescentar o nome novo à lista. O único campo que gera erro é o id: sem ele não dá para saber se o anúncio é novo.

Detalhes do ZAP:
- IPTU vem **anual** (`yearlyIptu`) e é dividido por 12.
- O preço de venda é o item de `pricingInfos` com `businessType == "SALE"`.
- A URL vem relativa e ganha o domínio.
- As fotos vêm como modelo (`{action}`, `{width}x{height}`) e são preenchidas com `fit-in` e `870x653`. Vídeos ficam de fora.
- `elevador` é `True` se `ELEVATOR` está nas amenidades, senão `None` ("não informado", não "não tem").

**Validação mínima.** Depois de normalizar, `coleta.valido()` exige id, URL e preço. O que não passa conta como inválido e não é gravado. Se mais da metade de uma página (ou da rodada) for inválida, o portal provavelmente mudou o formato: a rodada grava `erro="schema"` e para.

**Gravação.** `repo.upsert_listings` usa `INSERT ... ON CONFLICT(id) DO UPDATE`. O anúncio novo entra com `first_seen = last_seen = agora`. O já visto tem os campos do portal sobrescritos (preço novo, por exemplo) e `last_seen`, `ativo=1` e `rodadas_ausente=0` atualizados. `first_seen` e `cluster_id` nunca são tocados.

**Datas como texto.** Todas as datas vão para o banco em UTC e com microssegundos (`isoformat(timespec="microseconds")`). Com formato fixo, comparar as strings no SQL (`publicado_em >= ?`) é o mesmo que comparar as datas.

**Inativos (ADR 0003).** Como a rodada para no primeiro conhecido, um anúncio antigo que não veio pode só não ter sido alcançado. Por isso só conta ausência quem foi publicado depois do anúncio mais antigo da rodada:

```python
corte = min(i.publicado_em for i in rodada.listings)
# ativos do portal com publicado_em >= corte que não vieram: rodadas_ausente += 1
# rodadas_ausente >= 3 -> ativo = 0
```

### Decisões e alternativas descartadas

- **`ativo=false` só para quem deveria ter aparecido** (ADR 0003, decisão do usuário). A regra literal da fase ("sumiu há 3 rodadas") desativaria quase tudo, porque a rodada normal não revê anúncios antigos.
- **Só página vazia encerra a busca.** A primeira ideia era "página com menos de 24 = acabou". O dry-run real devolveu 21 anúncios pedindo 24, com mais de 5 mil resultados. A regra antiga teria parado na página 1. O custo da regra nova é uma requisição a mais quando a busca termina de verdade, o que com milhares de resultados não acontece.
- **`--dry-run` faz uma requisição real.** Na Fase 1 ele só mostrava o plano. A fase pede "imprime tabela resumida sem gravar", e uma tabela precisa de dados. Ele busca só a primeira página e não grava anúncios, mas grava a rodada em `source_runs` com `dry_run=1`. Assim a requisição conta no teto diário e um bloqueio no dry-run também suspende o portal.
- **`--salvar-resposta`** (só com `--dry-run`) grava a resposta crua. É o jeito de renovar a fixture com uma requisição só, sem rodar a prova de acesso inteira.
- **`anunciante_tipo` pelo `contractType`:** `REAL_ESTATE` vira `imobiliaria` e `OWNER` vira `particular`. Na Fase 0 o `account` sempre vinha preenchido e não servia para distinguir. Nos 210 anúncios reais todos são `REAL_ESTATE`; `OWNER` é o valor que a glue-api usa para pessoa física, mas ainda não apareceu.
- **Destaques (`superPremium`) ignorados:** não seguem a ordem por data e quebrariam a regra de "parar no conhecido".
- **Mesmo id em duas páginas** (anúncio publicado durante a paginação empurra a lista): fica só a primeira ocorrência.
- **Rodada com erro não marca ausentes:** se a rodada parou no meio, a janela coberta pode ter buraco.
- **`limpar_fixture.py` pula portal sem resposta crua.** Antes, faltar qualquer arquivo de `scripts/_saida/` derrubava o script. Numa cópia nova do repositório essa pasta não existe.

### O que deu errado e como resolvi

- **Página com 21 em vez de 24**, explicado acima. Só apareceu na requisição real; a fixture da Fase 0 tinha 24. Lição: o teste offline confirma que a lógica está certa, mas não o comportamento do portal. O dry-run real antes da carga inicial pegou o problema antes que ele custasse a carga inicial.
- **Teste de fotos falhou (26 contra 27):** um item de `medias` era `VIDEO`. O código estava certo em ignorar o vídeo; o teste foi corrigido.
- **Testes da Fase 1 quebraram com a migração 0002**, como esperado: o número de migrações mudou e `listings` ganhou a coluna interna `rodadas_ausente`, que não existe no `Listing`. Os testes foram atualizados.

### Se fosse fazer na mão

1. Criar `store/migrations/0002_publicacao_e_ausencia.sql` com `ALTER TABLE` para `listings.publicado_em`, `listings.rodadas_ausente` e `source_runs.dry_run`. Acrescentar `publicado_em` ao `Listing`, `dry_run` ao `SourceRun` e `rodadas_para_inativar: 3` ao `busca.yaml`.
2. Criar `texto.normalizar()` (NFKD, tira acentos, minúsculo, hífen vira espaço).
3. Em `sites/base.py`, mudar `search` para `search(busca, pagina)` e criar `ErroSchema`.
4. Criar `sites/zap.py`:
   - `params()` com os parâmetros da glue-api;
   - `search()`, que faz `self.sessao.get(URL_API, params=..., headers=HEADERS)` e extrai `search.result.listings`;
   - `normalize()` com os helpers tolerantes;
   - registrar em `sites/__init__.py`.
5. Em `store/repo.py`: `portal_vazio`, `ids_conhecidos`, `upsert_listings` (`ON CONFLICT DO UPDATE`) e `marcar_ausentes`.
6. Criar `coleta.coletar_portal` com o fluxo do diagrama acima, tratando `PortalBloqueou`, `TetoDiarioAtingido` e `ErroSchema`, e sempre gravando a `SourceRun` no fim.
7. Na CLI: `scrape` chama a rodada e imprime tabela e resumo; `run` percorre os portais com `pausa_entre_portais`.
8. Testes: `test_zap.py` (sobre a fixture) e `test_coleta.py` (com uma "rede falsa" que pagina um inventário sintético).
9. Um `--dry-run` real; se a tabela estiver certa, o `scrape` real (carga inicial).

### Como testar

```bash
uv run pytest                                   # 67 passed (offline)
uv run ruff check                               # All checks passed!
uv run imovelspy scrape --site zap --dry-run    # 1 requisição; tabela com ~21-24 anúncios
uv run imovelspy scrape --site zap              # rodada normal: em geral 1-2 páginas, "parada=achou_conhecido"
```

Os testes de rodada (`tests/test_coleta.py`) cobrem:
- carga inicial (10 páginas);
- parada no conhecido e teto de 5 páginas;
- página vazia;
- 403 e 429: suspende, pula a rodada seguinte e volta depois de 24 h;
- teto diário;
- schema quebrado e mais de 50% inválidos;
- resposta vazia e dry-run;
- upsert preservando `first_seen`;
- ausentes e reaparecimento.

Atenção: cada `scrape` real faz requisições ao ZAP e conta no teto diário de 25. Não rode em laço.

### Pendências

- **URL das fotos não foi aberta.** O modelo `fit-in`/`870x653` segue o padrão do site, mas nenhuma foto foi baixada para confirmar. Conferir na Fase 3, quando a foto for para o Telegram.
- **Aviso no Telegram quando um portal bloquear:** Fase 3, junto com o bot.
- **`scrape_listings()` em `imovelspy/__init__.py`**, previsto em `plano/01`, não foi criado: a CLI e, na Fase 3, a API chamam `coleta.coletar_portal` direto. Criar se for útil usar o pacote como biblioteca.
- Itens em `trabalhos-futuros.md`: lançamentos (`listingType=USED`), anúncio antigo que sai do ar, destaques.

## Fase 3 — MVP no Telegram (16/12/2026)

### O que foi construído

O fluxo ponta a ponta com o ZAP:

1. o anúncio novo é coletado;
2. passa pelo filtro do `busca.yaml`;
3. entra numa fila;
4. chega no bot novo (`@SearchAptoBot`) com álbum de fotos e botões ⭐ Interessa / 👎 Descartar;
5. o clique grava um evento e edita a mensagem.

Também foram feitos os centroides dos bairros (OpenStreetMap), os endpoints `/runs`, `/alerts/*` e `/feedback`, três workflows `[Casa]` para o n8n e os comandos `imovelspy alerts backfill | send` e `imovelspy telegram chat-id`.

Duas decisões do usuário mudaram o plano:
- **ADR 0005:** quem fala com o Telegram é o `imovelspy`, não o n8n.
- **Backfill:** o estoque já coletado (211 anúncios) foi alertado uma vez. 36 passaram no filtro e 3 foram enviados como teste.

### Como funciona por dentro

**Filtro (`pipeline/filters.py`).** A classe `Filtro` normaliza uma vez os nomes do `busca.yaml` (principais, sinônimos, arredores) e avalia cada `Listing`, devolvendo um `Resultado`:

```python
@dataclass
class Resultado:
    passou: bool
    reprovas: list[str]      # "banheiros 1 < 2", "bairro Messejana fora do raio (4,1 km de Montese)"
    faltando: list[str]      # obrigatório não informado -> passa com aviso
    bairro_alvo: str | None  # bairro principal a que ele "pertence"
    via: "principal" | "raio" | "arredor_nome"
    distancia_km: float | None
```

A ordem das regras de bairro importa:
1. **Nome principal primeiro**, mesmo que a coordenada esteja longe. A coordenada vem do portal e às vezes está errada; o nome que o anunciante escolheu é mais confiável para os bairros que queremos.
2. **Com coordenada**, vale só o raio de 1,5 km (`plano/00`). Um "Damas" com coordenada a 4 km reprova.
3. **Sem coordenada**, vale a lista de arredores por nome.

O `Resultado` não é guardado no banco. A mensagem chama o filtro de novo na hora de formatar (é determinístico), para saber o que falta e por qual via o anúncio passou.

**Geo (`pipeline/geo.py`).** Haversine (distância sobre a esfera) e "centroide mais próximo" por força bruta: são 10 bairros, então não vale índice espacial. Os centroides vêm de `config/bairros.yaml`, gerado por `scripts/gerar_bairros.py` com uma consulta ao Nominatim por bairro (ADR 0004).

**Fila (`alertas.py` + `repo.py`).** O `coletar_portal` agora devolve `novos_ids` (o `upsert_listings` passou a devolver a lista, não só a contagem). Para cada novo que passa:

```python
cluster = repo.garantir_cluster(conn, item.id)      # 1 cluster por anúncio até a Fase 4
repo.enfileirar_alerta(conn, cluster, item.id)      # INSERT OR IGNORE
```

"Nenhum anúncio alertado duas vezes" é garantido pelo banco, não pelo código: a migração `0003` cria `UNIQUE INDEX ... ON alerts(cluster_id) WHERE tipo = 'novo'`. Mesmo um bug que tente enfileirar de novo vira um `INSERT OR IGNORE` sem efeito. O índice é parcial porque a queda de preço (Fase 5) vai poder repetir.

**Envio (`envio.py` + `telegram.py`).** `enviar_pendentes`:
1. pega até 20 alertas;
2. manda o álbum (`sendMediaGroup` com até 4 fotos, ou `sendPhoto` se houver uma só);
3. manda o texto com os botões;
4. só então grava `enviado_em` e `telegram_message_id` e põe o imóvel em `user_status='novo'`.

Se o texto falhar, o alerta fica pendente e o erro vai para `alerts.erro`. Se o erro for 401, 403 ou 404 (token, bot bloqueado, chat errado), o envio para na hora, para não repetir o mesmo erro 20 vezes. A foto é opcional: uma foto que falha não segura o alerta.

O token vai na URL da Bot API, então o cliente embrulha qualquer exceção de rede num `TelegramErro` que só tem o nome do erro:

```python
except Exception as e:  # a mensagem original pode conter a URL com o token
    raise TelegramErro(metodo, None, f"falha de rede ({type(e).__name__})") from None
```

O `from None` também corta o traceback encadeado, que mostraria a URL.

**Clique (`envio.processar_clique`).** Recebe o update inteiro do Telegram, que o n8n repassa sem mexer. Ele:
1. confere se o chat é o `TELEGRAM_CHAT_ID`, porque o webhook é público;
2. interpreta `callback_data = "fb:<cluster>:<ação>"`;
3. grava em `feedback_events` (`de` → `para`) e atualiza `user_status`; clique repetido no mesmo status não gera evento;
4. reformata a mensagem com a linha "Status" e o botão ativo marcado ✅, e edita com `editMessageText`;
5. responde o clique (`answerCallbackQuery`), senão o botão fica girando no celular.

**API e n8n.** `POST /runs` roda `rodar_portais`, que também é usada pelo `imovelspy run`, para as duas portas de entrada não terem cópias da lógica. Uma `threading.Lock` impede duas rodadas ao mesmo tempo (409). Os workflows são só fios:

```
[Casa] Agendador:      Schedule 0 8,12,16,20 * * *  → POST /runs → POST /alerts/send
[Casa] Enviar alertas: Schedule 30 8-23 * * *       → POST /alerts/send
[Casa] Callbacks:      Telegram Trigger (callback_query) → POST /feedback {{ $json }}
```

### Decisões e alternativas descartadas

- **O Python envia ao Telegram (ADR 0005).** O nó Telegram do n8n não monta álbum de tamanho variável nem teclado dinâmico, e o nó HTTP não usa a credencial do Telegram. A alternativa eram 4 ramos no workflow (1 a 4 fotos) e botões fixos, frágil e sem teste.
- **Backfill do estoque**, decisão do usuário. Sem ele, os 211 anúncios da Fase 2 nunca seriam avisados. O comando fica útil sempre que um filtro mudar.
- **Escutar só em `127.0.0.1`.** Testei de dentro do contêiner do n8n: `wget http://host.docker.internal:8787/health` funciona, porque o Docker Desktop encaminha para o localhost do Windows. Não foi preciso abrir a porta na rede. O token da API (`IMOVELSPY_API_TOKEN`) ficou opcional.
- **Sem botão "Desfazer" nesta fase.** O outro botão já desfaz: de ⭐ para 👎 e volta. Motivos de descarte e os outros status são da Fase 7.
- **Centroide do OSM, e não um polígono do bairro.** Medir até a borda seria mais justo com bairros grandes, mas exigiria guardar e testar polígonos. A regra do plano fala em "centroide".
- **Mensagem sem nota, riscos e mediana do m²**, como pede a fase. O preço do m² do próprio anúncio já aparece.
- **`elevador` não informado aparece como "elevador não informado"**, não como "sem elevador": o ZAP só marca quando tem.

### O que deu errado e como resolvi

- **O Montese não saiu no Nominatim:** o resultado vinha sem o campo `city` no endereço. Passei a aceitar a cidade pelo `display_name` também.
- **O ruff sugeriu trocar `linha.keys()` por `linha`** num `sqlite3.Row`. Estaria errado: iterar um `Row` devolve os **valores**. Ficou com `noqa` e um comentário explicando.
- **Testes de migração quebravam a cada migração nova** (contavam 2, depois 3). Agora contam os arquivos da pasta.
- **Coordenada errada no portal:** um anúncio da "Barra do Ceará" aparece a 0,8 km de Farias Brito, quando o bairro fica a uns 5 km. Passa no raio. Anotado em `trabalhos-futuros.md`.

### Se fosse fazer na mão

1. `scripts/gerar_bairros.py`: para cada bairro principal, GET em `https://nominatim.openstreetmap.org/search?q=<bairro>, Fortaleza, Ceará, Brasil&format=jsonv2&addressdetails=1`, com User-Agent próprio e 1 s entre consultas. Escolher o resultado `boundary` em Fortaleza e gravar lat/lon em `config/bairros.yaml`.
2. `pipeline/geo.py` (haversine) e `pipeline/filters.py` (regras acima).
3. Migração `0003_alertas.sql` com as colunas novas de `alerts` e o índice único parcial.
4. Em `repo.py`: `garantir_cluster`, `enfileirar_alerta`, `alertas_pendentes`, `marcar_alerta_enviado`, `registrar_feedback`, `status_atual`.
5. `alertas.py` (fila e formatação), `telegram.py` (cliente com `chamar(metodo, **payload)`), `envio.py` (envio e clique).
6. Endpoints em `api.py`; comandos `alerts backfill`, `alerts send` e `telegram chat-id` na CLI.
7. Workflows do n8n: três, com os nós da seção acima. Importar, escolher a credencial no Telegram Trigger, ativar.
8. BotFather → token no `.env` → `/start` no bot → `imovelspy telegram chat-id` → `alerts backfill` → `alerts send --limite 3`.

### Como testar

```bash
uv run pytest                                  # 121 passed (offline, Telegram e portal falsos)
uv run ruff check
uv run imovelspy alerts backfill               # avaliados=211 passaram=36 enfileirados=36 (1ª vez)
uv run imovelspy alerts send --limite 3        # 3 alertas chegam no bot, com álbum
curl http://127.0.0.1:8787/alerts/pending      # com o serve no ar: a fila restante
```

### Pendências

- **Teste real dos botões e importação dos workflows no n8n:** dependem do usuário. Passo a passo em `docs/operacao.md`. *A fase só fecha depois desse teste.* (Ver a nota de 16/12 abaixo: sem credencial no n8n.)
- 33 alertas do backfill ainda na fila. Saem 20 por hora pelo `[Casa] Enviar alertas`, ou com `imovelspy alerts send`.
- Anúncios de "repasse" (preço = ágio) passam no filtro. Já anotado em `trabalhos-futuros.md` desde a Fase 0; vale priorizar.
- A mesma oferta aparece duas vezes (ex.: dois "Jacarecanga, R$ 470 mil, 80 m²" com ids diferentes). É a deduplicação da Fase 4.

### Nota de 16/12/2026: cliques por long polling (ADR 0006)

O n8n do usuário só aceita uma credencial de Telegram, e ela é do Job Hunter. Por isso o workflow `[Casa] Callbacks` (Telegram Trigger) foi removido, e o próprio `imovelspy serve` passou a buscar os cliques.

**Como funciona.** O `serve` cria o app com `create_app(ouvir_cliques=True)`. No ciclo de vida do FastAPI (`lifespan`), ele liga uma thread daemon (`cliques.OuvinteCliques`) que repete:

```python
updates = tg.atualizacoes(offset, espera_s=25, tipos=["callback_query"])
for u in updates:
    offset = u["update_id"] + 1        # confirma antes de processar: erro não trava a fila
    envio.processar_clique(conn, busca, centroides, tg, u)
```

O `getUpdates` com `timeout=25` é o "long polling": o Telegram segura a conexão até chegar um clique, ou até 25 s. Assim o clique aparece quase na hora, sem martelar a API. Mandar `offset = último + 1` é como se confirma ao Telegram o que já foi lido. Falhas de rede esperam 5, 10, 30 e 60 s; um 401 (token recusado) desliga o ouvinte.

**Por que long polling, e não webhook próprio.** Um webhook exigiria URL pública só para o Apto Hunter. O cloudflared existente é do Job Hunter, e mexer nele quebraria a separação. O long polling só faz conexões de saída.

**Consequência.** Os cliques dependem do `serve` estar no ar, a mesma condição da coleta. Clique com o serviço parado espera até 24 h no Telegram.

**Teste.** `tests/test_cliques.py`, com 6 testes:
- a rodada processa os cliques e avança o offset;
- um clique com erro não trava a fila;
- a thread sobrevive a um erro e para quando pedido;
- um 401 desliga o ouvinte;
- o app liga o ouvinte e o `/health` mostra isso;
- sem Telegram no `.env`, o app sobe sem ouvinte.

Ao subir o `serve` de verdade, as 7 atualizações guardadas no bot foram consumidas. Eram mensagens comuns (`/start`), nenhum clique.

### Nota de 16/12/2026: fase fechada

Critérios de aceite conferidos no uso real:

- **Rodada real gera alerta:** 43 alertas enviados (36 do backfill e os novos da rodada disparada pelo n8n às 11:42), 3 na fila no momento do fechamento.
- **Nenhum anúncio alertado duas vezes:** um alerta por cluster, garantido pelo índice único `alerts(cluster_id) WHERE tipo='novo'`.
- **Botões gravam evento e editam a mensagem:** três cliques do usuário no imóvel 1 (⭐ → 👎 → ⭐) viraram três linhas em `feedback_events` (`novo→interessa`, `interessa→descartado`, `descartado→interessa`), e a mensagem foi editada a cada clique.
- **Workflows em `n8n/` e Job Hunter intocado:** `[Casa] Agendador` e `[Casa] Enviar alertas` importados e ativos, sem credencial do Telegram (ADR 0006).

Observação: quando o usuário subiu o `serve` no terminal dele com o meu ainda no ar, o log registrou `409 Conflict` ("terminated by other getUpdates request"). Era o esperado, com dois ouvintes no mesmo bot. O meu foi desligado em seguida. É o caso descrito em `docs/manutencao.md` ("Bot não responde aos botões", item 3).

Próxima fase: 4 (OLX + deduplicação + alarme de fonte).
