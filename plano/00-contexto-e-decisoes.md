# 00 — Contexto e decisões

Fonte da verdade do projeto. Se algo mudar, mude aqui primeiro e registre em `docs/decisoes/`.

## Objetivo

Receber no Telegram, sem precisar abrir portal nenhum, os apartamentos à venda que valem a visita, já com contexto: preço, custo mensal, preço do m² comparado ao bairro, riscos e nota.

## Escopo

- Uso próprio, um usuário, um chat.
- Sem front-end. A interface é o Telegram.
- Fora do escopo: virar produto, multiusuário, ImovelWeb, QuintoAndar, coleta separada do VivaReal, sites de imobiliárias locais (ver `trabalhos-futuros.md`).

## Filtros da busca (refletir em `config/busca.yaml`)

| Filtro | Valor | Tipo | Onde é aplicado |
| --- | --- | --- | --- |
| Negócio | Compra | Obrigatório | Na requisição ao portal e no nosso filtro |
| Tipo | Apartamento | Obrigatório | Na requisição ao portal e no nosso filtro |
| Preço do imóvel | até R$ 500.000 (sem somar condomínio/IPTU) | Obrigatório | Na requisição ao portal e no nosso filtro |
| Quartos | mínimo 2 | Obrigatório, **maior prioridade** | Na requisição ao portal e no nosso filtro |
| Banheiros | mínimo 2 | Obrigatório | **Só no nosso filtro** |
| Vagas | mínimo 1 | Obrigatório | **Só no nosso filtro** |
| Elevador | não exigido | Só informativo | — |
| Bairros principais | Benfica (inclui Gentilândia), Parquelândia, Rodolfo Teófilo, Fátima, Aldeota, Meireles, Centro, Montese, José Bonifácio, Farias Brito | Obrigatório (ou arredores) | Nosso filtro |
| Arredores por distância | até 1,5 km do centroide de qualquer bairro principal | Usa lat/lon do anúncio | Nosso filtro |
| Arredores por nome | Jardim América, Damas, Amadeu Furtado, Bela Vista, Pan Americano, São Gerardo, Jacarecanga, Praia de Iracema, Joaquim Távora, Dionísio Torres, Varjota, Mucuripe | Para anúncio sem coordenada | Nosso filtro |

Por que banheiros e vagas ficam fora da requisição (decisão de 15/12/2026): se o portal filtrar por eles, ele descarta do lado dele os anúncios que não informam o campo, e a regra "dado faltando passa" nunca chega a valer. O usuário quer avaliar esses anúncios. Quartos continuam na requisição por serem a prioridade e por cortarem muito volume.

Regras de bairro:
- Compare nomes normalizados (sem acento, minúsculo, sem hífen). "Gentilândia" conta como Benfica.
- Anúncio com coordenada: vale o raio. Sem coordenada: vale a lista de nomes (principais + arredores).
- Anúncio que falha num obrigatório numérico mas não informa o campo (ex.: banheiros ausente) passa, com a marca "dado faltando" na mensagem.

## Decisões técnicas

| Decisão | Escolha | Motivo |
| --- | --- | --- |
| Coletor | Pacote Python próprio `imovelspy`, estilo JobSpy | Não existe equivalente para portais BR (HomeHarvest só cobre EUA; `zapimoveis_scraper` do PyPI está parado). Pacote é testável e reaproveitável |
| Onde roda | PC do usuário, mesma instância do n8n do Job Hunter, mas tudo separado | IP residencial passa nos bloqueios; PC fica ligado das 8h às 0h |
| Orquestração | n8n chama o serviço local do `imovelspy` por HTTP | n8n faz agenda, Telegram e callbacks; regra de negócio fica no Python, onde dá para testar |
| Banco | SQLite próprio em `data/apto.db` | Um usuário, volume pequeno, zero infraestrutura, separado do Job Hunter |
| Apify | Não usar | Decisão do usuário. Atores só como referência de leitura |
| LLM | Claude (API da Anthropic), chamado pelo serviço Python. Provedor continua configurável no `.env` (`LLM_PROVIDER=anthropic`, ou `none` para desligar) | Decisão do usuário (15/12/2026). Prompt versionado no repo e testável com respostas gravadas |
| Telegram | Bot novo, exclusivo do projeto | Separação total do Job Hunter |

## Fontes de dados

| Portal | Como os dados saem | Prioridade |
| --- | --- | --- |
| ZAP | API JSON interna (`glue-api.zapimoveis.com.br/v2/listings`, parâmetros `portal`, `business`, `listingType`, `usageTypes`, `addressState`, `addressCity`, `size`, `from`). Exige `curl_cffi` (TLS de Chrome). Máx. 24 por página | Fase 2 |
| VivaReal | Mesma API e **mesmos anúncios** do ZAP (Fase 0). Não é coletado à parte | — |
| OLX | JSON `"ads":[...]` dentro do payload RSC (`self.__next_f.push`) da página de busca; não tem mais `__NEXT_DATA__` (Fase 0). Bloqueia o TLS do `requests`. Tem anúncios de particulares | Fase 4 |
| QuintoAndar | Não atende Fortaleza (Fase 0). Fora do escopo | Futuro |
| ImovelWeb | Cloudflare. Fora do escopo | Futuro |

Referências de leitura para os coletores: atores `haketa/zapimoveis-scraper`, `don.eich/brazil-realestate-multiportal`, `solidcode/olx-brazil-scraper` (Apify), Fredy (`orangecoding/fredy`) para deduplicação e providers.

## Riscos conhecidos

- Portal muda o formato: coletor quebra calado. Mitigação: alarme de fonte zerada + fixtures + validação de schema.
- Bloqueio do IP de casa: frequência baixa, pausa entre requisições, um portal por vez.
- Termos de uso dos portais costumam vetar coleta automatizada: uso pessoal, volume de humano, nada republicado.
