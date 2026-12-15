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

