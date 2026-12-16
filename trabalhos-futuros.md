# Trabalhos futuros

Ideias, regras e produtos fora do escopo atual. Qualquer um (usuário ou Claude Code) acrescenta aqui. Formato: título, contexto em 1–2 linhas, de onde veio, e status (`ideia`, `priorizado`, `feito`, `descartado`).

## Fontes de dados

- **ImovelWeb.** Protegido por Cloudflare; exige outra abordagem (navegador real). Muitos anúncios repetem o ZAP. Origem: pesquisa inicial. `ideia`
- **Sites de imobiliárias locais de Fortaleza.** Um coletor por site; avaliar quais têm inventário que não está nos portais. Origem: pesquisa inicial. `ideia`
- **Leilões (Caixa e outros).** Imóveis abaixo do mercado, mas com regras próprias. `ideia`
- **QuintoAndar.** Hoje não atende Fortaleza: são 87 cidades, nenhuma no Ceará. Reavaliar se o portal chegar aqui; o slug seria `fortaleza-ce-brasil`. Origem: Fase 0 (ADR 0001). `ideia`
- **Filtrar por bairro na própria requisição.** Só 3/24 (ZAP) e 2/50 (OLX) dos anúncios da cidade caíram nos bairros-alvo. Pedir aos portais só os bairros de interesse cortaria muito volume e páginas. Falta descobrir se a glue-api aceita vários `addressLocationId` (`BR>Ceara>NULL>Fortaleza>Barrios>Benfica`) e se a OLX tem um parâmetro de bairro. Origem: Fase 0. `ideia`

- **Coordenada do portal incoerente com o bairro.** No ZAP, um anúncio da "Barra do Ceará" veio com coordenada a 0,8 km de Farias Brito (o bairro fica a ~5 km) e passou no raio. Ideia: desconfiar da coordenada quando o bairro declarado for conhecido e estiver longe do ponto. Origem: Fase 3. `ideia`
- **Comando `/rodar` e limite de 4 rodadas por dia.** Hoje o limite efetivo é o teto de 25 requisições/dia por portal; o número de rodadas não é contado. Ao criar o `/rodar` (Fase 7), decidir se ele conta nas 4. Origem: Fase 3. `ideia`

## Inteligência

- **Aprender com seus descartes.** Usar os motivos de `feedback_events` para ajustar pesos da nota ou exemplos no prompt. Origem: decisão de guardar histórico de feedback. `ideia`
- **Distância e tempo até pontos importantes.** Calcular trajeto até endereços definidos pelo usuário. `ideia`
- **Detecção de golpe.** Preço muito abaixo da mediana + fotos repetidas em outros anúncios. Referência: Fredy. `ideia`
- **Estimativa de preço justo.** Modelo simples por bairro, área, quartos, vagas. `ideia`
- **Ficha da visita.** Checklist enviado quando o status vira `visita_marcada` (infiltração, orientação do sol, barulho, vaga coberta, documentação). `ideia`

## Produto

- **Virar produto / multiusuário.** Exigiria revisão jurídica (termos dos portais, LGPD), infraestrutura fora do PC e cobrança. Há demanda: briefing no Workana (2025) pede exatamente isso. Origem: conversa de escopo, dez/2026. `ideia`
- **Aluguel.** Mesmo motor com filtros de aluguel (QuintoAndar é forte nisso). `ideia`
- **Outras cidades.** Config por cidade. `ideia`

## Regras de negócio a considerar

- **Lançamentos e imóveis na planta ficam de fora no ZAP.** A requisição usa `listingType=USED` (herdado da prova de acesso). Decidir se lançamentos interessam; se sim, testar `listingType=DEVELOPMENT` numa rodada à parte. Origem: Fase 2. `ideia`
- **Anúncio antigo que sai do ar continua `ativo=1`.** Pela regra de paginação, só os anúncios recentes são revistos (ADR 0003). Para os antigos, revisitar a página do anúncio, de preferência só os que o usuário está acompanhando (status no pipeline). Origem: Fase 2. `ideia`
- **Anúncio de "repasse".** Na OLX, 30 de 50 anúncios da busca eram repasse: o preço mostrado é o ágio (R$ 30–75 mil), não o valor do imóvel, e o comprador assume o financiamento. Esses anúncios distorcem a mediana do m² e passam fácil no teto de preço. Decidir: excluir, marcar à parte ou alertar com aviso. Detectar por "repass" no título/descrição e por preço/m² absurdamente baixo. Origem: Fase 0. `ideia`
- **IPTU do ZAP é anual** (`yearlyIptu`). A mensagem mostra IPTU/mês, então é preciso dividir por 12 na normalização. Conferir a unidade do IPTU da OLX. Origem: Fase 0. `ideia`

## Técnico

- **Autenticação no serviço local.** Hoje o `imovelspy serve` não tem autenticação e escuta só em `127.0.0.1`. Se o n8n em Docker exigir `--host 0.0.0.0`, avaliar um token simples no header. Origem: Fase 1. `ideia`
- **Aviso do Starlette sobre `httpx` no `TestClient`.** A versão instalada marca o uso como obsoleto e sugere outro pacote. Revisar ao atualizar dependências. Origem: Fase 1. `ideia`
- **Destaques do ZAP (`superPremium`) ignorados.** Eles vêm fora da ordem por data. Se algum destaque relevante não aparecer na lista normal, avaliar ler esse bloco à parte. Origem: Fase 2. `ideia`
- **Detecção de captcha por marcadores.** Funciona para as páginas de bloqueio vistas na Fase 0 (Cloudflare). Se um portal mudar a página de bloqueio, revisar `MARCADORES_CAPTCHA` em `http.py`. Origem: Fase 1. `ideia`
