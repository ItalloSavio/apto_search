# CLAUDE.md — Apto Hunter

Você está construindo o Apto Hunter: bot pessoal de busca de apartamentos à venda em Fortaleza, com coleta em Python, orquestração no n8n e saída no Telegram. Uso próprio, um único usuário.

## Antes de qualquer tarefa

1. Leia `plano/00-contexto-e-decisoes.md` e `plano/01-arquitetura.md`.
2. Leia o arquivo da fase pedida em `plano/fases/`.
3. Leia `docs/story.md` para saber onde o projeto parou.
4. Se algo na fase contradiz o contexto, pare e pergunte. Não invente decisão.

## Regras do projeto

- **Separação total do Job Hunter.** Repositório, banco, bot do Telegram, credenciais e workflows do n8n são próprios. Nunca leia, escreva ou reaproveite nada do Job Hunter. Workflows do n8n levam o prefixo `[Casa]` e a tag `casa`.
- **Sem Apify e sem serviço pago de scraping.** A coleta é nossa, no pacote `imovelspy`. Atores do Apify servem só como referência de leitura (campos, endpoints), nunca como dependência.
- **Coleta educada.** No máximo 4 rodadas por dia, um portal por vez, sempre ordenado por mais recentes. Nada de paralelismo, nada de contornar captcha. Limites (valores em `config/busca.yaml`):
  - **Rodada normal:** pagina até encontrar um anúncio já visto no banco, com teto de **5 páginas** por portal.
  - **Carga inicial:** uma única vez por portal (banco vazio para aquele portal), até **10 páginas**.
  - **Pausa** aleatória de 3 a 8 s entre páginas do mesmo portal, e de 10 a 20 s entre um portal e outro.
  - **Teto diário:** no máximo **25 requisições por portal por dia** fora da carga inicial. Atingiu o teto, para aquele portal até o dia seguinte.
  - **Freio de emergência:** um único 403, 429 ou captcha para aquele portal na hora e o suspende por 24 h (registrado em `source_runs` e avisado no Telegram). Nada de retry nesses casos.
- **LGPD.** Não guarde nome, telefone, e-mail ou CRECI de anunciante. Guarde só `anunciante_tipo` (imobiliária, particular, desconhecido) e o link do anúncio.
- **Segredos só em `.env`** (fora do git). `.env.example` sempre atualizado. Nunca imprima token em log.
- **Filtros vêm de `config/busca.yaml`**, nunca hardcoded.
- **Todo coletor tem fixture.** Resposta real do portal salva em `tests/fixtures/<portal>/` e teste que roda offline sobre ela. Fixture não pode conter dado pessoal de anunciante (limpe antes de salvar).
- **Python 3.11+, `uv` para dependências, `ruff` + `pytest`.** Tipos com `pydantic`. HTTP com `curl_cffi` (impersonate Chrome).
- **Commits pequenos**, mensagem em português no imperativo ("Adiciona coletor da OLX").

## Definição de pronto (vale para toda fase)

Uma fase só está pronta quando:

1. Os critérios de aceite do arquivo da fase passam.
2. `uv run pytest` e `uv run ruff check` passam.
3. A pasta `docs/` foi atualizada conforme `plano/03-guia-pasta-docs.md`, incluindo a entrada da fase em `docs/story.md`.
4. Ideias que surgiram e ficaram fora do escopo foram anotadas em `trabalhos-futuros.md`.
5. Você me mostrou um resumo: o que fez, o que testou, o que ficou pendente.

## Como se comportar

- Explique decisões técnicas no `docs/story.md` em linguagem de quem vai reimplementar na mão: o porquê, não só o quê.
- Se um portal bloquear (403, 429, captcha), não tente contornar com técnicas agressivas. Registre no relatório e me avise.
- Se uma fase ficar grande demais para uma sessão, divida e diga onde parou no `docs/story.md`.
