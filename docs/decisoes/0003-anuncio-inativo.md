# 0003 — Quando um anúncio vira inativo

- **Data:** 15/12/2026
- **Status:** aceita (decisão do usuário)
- **Depende de:** 0002-escopo-de-portais-e-paginacao

## Contexto

A Fase 2 pedia "marcar `ativo=false` o que sumiu há 3 rodadas". Só que a regra de paginação do ADR 0002 faz a rodada normal parar no primeiro anúncio já visto, em geral na página 1 ou 2. Os anúncios mais antigos nunca são revistos. Para eles, "não apareceu na rodada" não quer dizer "saiu do ar". Aplicada ao pé da letra, a regra marcaria quase o banco inteiro como inativo depois de 3 rodadas.

## Decisão

Só conta ausência de quem **deveria ter aparecido**.

A busca vem ordenada por data de publicação, da mais nova para a mais antiga. Então uma rodada cobre, sem buracos, tudo o que foi publicado desde o anúncio mais antigo que ela viu (o "corte"). Um anúncio ativo publicado depois do corte que não veio na lista saiu da busca: foi removido, vendido ou teve o preço aumentado acima do filtro.

- Cada rodada assim soma 1 em `listings.rodadas_ausente`.
- Ao chegar em `coleta.rodadas_para_inativar` (3), o anúncio vira `ativo=0`.
- Se ele reaparecer, volta a `ativo=1` com contador zerado.
- Anúncios mais antigos que o corte não são tocados e continuam ativos.
- Rodada com erro (bloqueio, teto diário, schema) não conta ausência: a janela coberta pode estar incompleta.

## Consequências

- Migração `0002`: colunas `listings.publicado_em` e `listings.rodadas_ausente`.
- Anúncio antigo que sai do ar continua `ativo=1` no banco. Detectar isso exige revisitar o anúncio, o que fica para uma fase futura (`trabalhos-futuros.md`), de preferência só para os anúncios que o usuário está acompanhando.
