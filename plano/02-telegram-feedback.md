# 02 — Telegram e feedback

O bot não é só "aprova ou recusa". Cada imóvel tem um **status** que anda num funil, e **todo clique vira um evento** guardado em `feedback_events`. Assim dá para ver o histórico de cada imóvel e, depois, o padrão das suas decisões.

## Mensagem de alerta

```
🏠 Apto 3q · 78 m² · Benfica              Nota 8/10
R$ 420.000  (R$ 5.385/m², 12% abaixo da mediana do bairro)
Condomínio R$ 450 · IPTU R$ 90/mês · 2 vagas · sem elevador
Portais: ZAP, OLX · no mercado há 3 dias

✅ Por que: 2 suítes, reformado, perto da Av. 13 de Maio
⚠️ Riscos: "aceita só à vista"

[link]
```

Fotos: até 4, em media group, antes do texto. Queda de preço usa o mesmo formato com cabeçalho `📉 Baixou R$ 20.000 (era R$ 440.000)`.

## Status do imóvel

| Status | Quando |
| --- | --- |
| `novo` | Alerta enviado, sem ação |
| `interessa` | Você marcou interesse |
| `contato` | Falou com o anunciante |
| `visita_marcada` | Visita agendada |
| `visitado` | Visitou (pede nota de 1 a 5 e comentário) |
| `proposta` | Fez proposta |
| `descartado` | Descartado, sempre com motivo |
| `vendido` | Sumiu do portal ou você marcou |

Transições livres (você pode voltar de `descartado` para `interessa`). O que importa é que cada mudança gera evento.

## Botões (inline keyboard)

Na mensagem de alerta:

```
[⭐ Interessa]  [👎 Descartar]
[📞 Contatei]   [📅 Visita marcada]
[📝 Nota]       [📜 Histórico]
```

- **Descartar** troca o teclado por motivos: `Preço` · `Localização` · `Estado/reforma` · `Tamanho/planta` · `Condomínio alto` · `Documentação` · `Outro`. Depois do motivo, a mensagem é editada mostrando "Descartado: Preço" e um botão `↩️ Desfazer`.
- **Visitado** (aparece depois de `Visita marcada`) pede nota de 1 a 5 em botões e depois aceita um texto livre.
- **Nota** aceita texto livre: a próxima mensagem sua no chat vira comentário daquele imóvel (o bot confirma "Nota salva em Apto Benfica 78 m²").
- **Histórico** responde com a linha do tempo: quando chegou, mudanças de preço, cada status e nota.
- Depois de cada clique a mensagem original é editada (`editMessageReplyMarkup` / `editMessageText`) para mostrar o status atual. Nada de mensagem nova a cada clique.

`callback_data` no formato `fb:<cluster_id>:<acao>[:<valor>]` (máx. 64 bytes; se estourar, usar um id curto da tabela `alerts`).

## Comandos

| Comando | Resposta |
| --- | --- |
| `/pipeline` | Quantos imóveis em cada status |
| `/interessa` | Lista dos marcados como interessa, contato, visita |
| `/historico <id>` | Linha do tempo de um imóvel |
| `/descartados [semana]` | Descartados e motivos, com contagem por motivo |
| `/saude` | Status de cada fonte (última rodada, itens, erro) |
| `/rodar` | Força uma rodada agora |
| `/exportar` | CSV com todos os imóveis e o status atual |

## Resumo semanal (domingo, 20h)

- Novos na semana, por bairro.
- Mediana do m² por bairro e variação contra a semana anterior.
- Quedas de preço da semana.
- Seu funil: quantos você marcou interessa, visitou, descartou (e os 3 motivos mais comuns).
- Fontes com problema na semana.
