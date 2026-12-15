# 03 — Guia da pasta `docs/`

A pasta `docs/` é para o usuário conseguir manter, consertar e reimplementar o projeto sem o Claude Code. O Claude Code cria e atualiza estes arquivos ao fim de **toda** fase.

## Estrutura

```
docs/
├─ story.md                 # a história do projeto, fase por fase
├─ processo.md              # como o sistema funciona hoje, ponta a ponta
├─ arquitetura.md           # componentes, dados, endpoints (estado atual, não o plano)
├─ manutencao.md            # runbook: o que fazer quando algo quebra
├─ adicionar-portal.md      # passo a passo para criar um coletor novo
├─ adicionar-recurso.md     # passo a passo para filtro, comando ou relatório novo
├─ operacao.md              # instalar, subir, parar, atualizar, backup
└─ decisoes/
   └─ NNNN-titulo.md        # ADRs curtos: contexto, decisão, consequência
```

## `story.md` — o arquivo mais importante

É a narrativa de construção, escrita para quem vai programar na mão depois. Uma seção por fase, sempre neste formato:

```markdown
## Fase N — <nome> (<data>)

### O que foi construído
Parágrafo curto.

### Como funciona por dentro
Explique o fluxo como se fosse ensinar: qual arquivo chama qual, o que entra e sai,
por que essa ordem. Inclua trechos de código curtos dos pontos-chave.

### Decisões e alternativas descartadas
- Escolhi X em vez de Y porque ...

### O que deu errado e como resolvi
Erros reais encontrados (bloqueio, campo que mudou, teste que falhou) e a solução.

### Se fosse fazer na mão
Lista numerada de passos para reproduzir esta fase do zero, sem IA:
1. Criar arquivo ... com ...
2. ...

### Como testar
Comandos exatos e o resultado esperado.

### Pendências
O que ficou para depois (e foi para trabalhos-futuros.md, se for o caso).
```

Regras:
- Escreva em português, frases curtas, sem jargão gratuito.
- Nunca reescreva seções antigas; só acrescente. Correções vão numa nota datada na seção da fase atual.

## `processo.md`

Descreve o sistema como ele está agora, em ordem: agendamento → coleta → normalização → deduplicação → filtros → histórico/estatística → nota → alerta → feedback → relatórios. Atualizar sempre que uma etapa mudar.

## `manutencao.md` (runbook)

Uma entrada por problema, formato "Sintoma → Diagnóstico → Correção":

- Fonte retornou 0 itens (alarme no Telegram).
- Portal devolveu 403/429.
- Campo novo ou renomeado no JSON do portal.
- Bot não responde aos botões.
- Serviço `imovelspy serve` não sobe.
- Banco corrompido ou cheio → restaurar backup.
- LLM fora do ar ou caro demais → como desligar a nota sem parar os alertas.
- Atualizar fixture de um portal (comando, como limpar dado pessoal).

## `adicionar-portal.md`

Passo a passo baseado no coletor real mais recente: como investigar o portal no DevTools, onde criar o arquivo em `sites/`, interface `Site` a implementar, como salvar fixture, quais testes escrever, como registrar no `config/busca.yaml` e no `/saude`.

## `adicionar-recurso.md`

Receitas curtas para: novo filtro, novo campo no `Listing`, novo comando do Telegram, novo motivo de descarte, mudar o prompt do LLM (versão nova em `prompts/`), novo item no resumo semanal.

## Quando atualizar

| Fase | Arquivos que mudam |
| --- | --- |
| 0 | story, decisoes (resultado da prova de acesso) |
| 1 | story, operacao, arquitetura, processo (esqueleto) |
| 2 | story, processo, arquitetura, adicionar-portal, manutencao |
| 3 | story, processo, operacao, manutencao, adicionar-recurso |
| 4 | story, processo, adicionar-portal, manutencao |
| 5 | story, processo, arquitetura |
| 6 | story, processo, manutencao, adicionar-recurso |
| 7 | story, processo, adicionar-recurso |
| 8 | todos: revisão final de consistência |
