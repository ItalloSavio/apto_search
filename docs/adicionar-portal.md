# Adicionar um portal

Passo a passo para criar um coletor novo. O exemplo é o coletor do ZAP (`src/imovelspy/sites/zap.py`), o primeiro feito.

Antes de tudo: o portal precisa caber nas regras do `CLAUDE.md`. Sem serviço pago de scraping, sem contornar captcha, sem paralelismo, com fixture limpa de dado pessoal.

## 1. Investigar o portal (sem código do pacote)

1. Abra a busca do portal no navegador, já com os filtros (venda, apartamento, Fortaleza, até R$ 500 mil, 2+ quartos, mais recentes).
2. No DevTools, aba **Network**, filtre por `Fetch/XHR` e recarregue. Procure uma requisição que devolva JSON com a lista de anúncios. No ZAP é `glue-api.zapimoveis.com.br/v2/listings`.
3. Se não houver API, veja o HTML da página: `__NEXT_DATA__` ou `self.__next_f.push` (Next.js), ou JSON dentro de `<script>`. A OLX é assim.
4. Anote:
   - URL, parâmetros de filtro, ordenação e paginação (no ZAP, `size`/`from`, no máximo 24 por página);
   - headers que o site manda e que parecem necessários (no ZAP: `x-domain`, `origin`, `referer`);
   - onde estão, no JSON, id, URL, preço, área, quartos, banheiros, vagas, bairro, coordenada, data de publicação e fotos;
   - quais campos são **dado pessoal** do anunciante (nome, telefone, CRECI, e-mail). Esses nunca entram no `Listing`.
5. Faça **uma** requisição de teste com `curl_cffi` (`impersonate="chrome"`) e guarde a resposta crua. Se vier 403, 429 ou captcha, pare e avise. Não insista.

O registro da investigação do ZAP e da OLX está em `docs/decisoes/0001-prova-de-acesso.md`.

## 2. Criar o coletor

Crie `src/imovelspy/sites/<portal>.py` com uma classe que herda de `Site` (`sites/base.py`):

```python
class Zap(Site):
    name: ClassVar[str] = "zap"        # igual ao nome em config/busca.yaml > coleta.portais
    por_pagina: ClassVar[int] = 24

    def search(self, busca: BuscaConfig, pagina: int = 0) -> list[dict]:
        resp = self.sessao.get(URL_API, params=self.params(busca, pagina), headers=HEADERS)
        return extrair_listings(resp.json())     # levanta ErroSchema se o caminho sumiu

    def normalize(self, raw: dict) -> Listing:
        ...
```

Regras:

- **`search` faz uma requisição e devolve uma página.** Não pagine dentro do coletor: quem decide quantas páginas buscar, quando parar e o que gravar é `imovelspy/coleta.py`, igual para todo portal.
- **Use sempre `self.sessao.get(...)`.** A sessão já faz pausa, teto diário, retry de rede e freio de emergência. Nunca crie outra sessão HTTP.
- **Mande na requisição** só negócio, tipo, cidade, preço máximo e quartos, lidos de `busca`. Banheiros e vagas **não** vão (ver `plano/00`). Ordene por mais recentes.
- **Se o formato da resposta não for o esperado**, levante `ErroSchema`. A rodada registra `erro="schema"`.
- **`normalize` é tolerante:** use helpers como `_primeiro(d, "nome1", "nome2")`, que tentam os nomes conhecidos e devolvem `None`. Campo ausente vira `None`, nunca exceção. A única exceção é anúncio sem id (`ValueError`), que a rodada conta como inválido.
- **`id` = `"<portal>:<id no portal>"`, URL absoluta, IPTU mensal** (o ZAP manda anual: divide por 12), `bairro_norm = texto.normalizar(bairro)`, `publicado_em` com fuso.
- **`anunciante_tipo`:** só `imobiliaria`, `particular` ou `desconhecido`. Nunca copie nome, telefone ou CRECI.

## 3. Registrar

- Em `src/imovelspy/sites/__init__.py`: `SITES = {Zap.name: Zap, Novo.name: Novo}`.
- Em `config/busca.yaml > coleta.portais`: acrescente o nome. A ordem da lista é a ordem das rodadas.
- O `/health` passa a mostrar o portal sozinho (ele lê `coleta.portais`).

## 4. Fixture

1. Salve uma resposta real: `uv run imovelspy scrape --site <portal> --dry-run --salvar-resposta scripts/_saida/<portal>_api__curl_cffi.json`. Isso faz uma requisição e não grava anúncios.
2. Ensine o `scripts/limpar_fixture.py` a limpar esse portal: chaves pessoais em `CHAVES_PESSOAIS`, objetos de anunciante em `OBJETOS_COM_NOME_DE_ANUNCIANTE`, e uma função `fixture_<portal>` chamada no `main()`.
3. Rode `python -X utf8 scripts/limpar_fixture.py`. Ele falha se sobrar algum dado pessoal.
4. Confira à mão com `grep` os nomes e números que você viu na resposta crua.
5. A fixture vai para `tests/fixtures/<portal>/`. A resposta crua (`scripts/_saida/`) nunca vai para o git.

## 5. Testes (offline)

Use `tests/test_zap.py` como modelo:

- normalização campo a campo de um anúncio real da fixture (pelo menos 10 campos);
- todos os anúncios da fixture normalizam, com preço e URL;
- nenhum campo de anunciante no `Listing` (procure as chaves pessoais no dump);
- anúncio com campos faltando vira `None`;
- variação de formato (lista em vez de número, número em texto);
- resposta vazia e schema quebrado (`ErroSchema`);
- parâmetros da requisição (filtros certos, sem banheiros e vagas).

As regras de paginação já estão cobertas em `tests/test_coleta.py` e valem para qualquer portal.

## 6. Primeira rodada real

```bash
uv run imovelspy scrape --site <portal> --dry-run   # 1 requisição, mostra a tabela
uv run imovelspy scrape --site <portal>             # 1ª vez = carga inicial (até 10 páginas)
```

Confira `source_runs` (itens, novos, erro) e a cobertura dos campos no banco. Depois, documente em `docs/story.md`.
