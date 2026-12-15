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
