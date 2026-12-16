# Adicionar um recurso

Receitas curtas. Depois de qualquer uma: `uv run pytest`, `uv run ruff check` e uma nota em `docs/story.md`.

## Novo filtro

1. Acrescente o valor em `config/busca.yaml` (seção `filtros`) e o campo em `models.Filtros` (com validação, ex.: `Field(ge=0)`).
2. Implemente em `pipeline/filters.py > Filtro._numericos` (ou um método novo chamado em `avaliar`). Regra da casa: campo **ausente** passa e vai para `r.faltando`; valor fora do limite vai para `r.reprovas`.
3. Teste em `tests/test_filters.py`: abaixo do limite, no limite exato e ausente.
4. Se o filtro puder ir na requisição ao portal, decida com cuidado: o portal descarta quem não informa o campo (ver `plano/00`).
5. Para reavaliar o estoque com o filtro novo: `uv run imovelspy alerts backfill` (só enfileira quem nunca foi alertado).

## Novo campo no `Listing`

1. Campo em `models.Listing` (opcional, `None` por padrão).
2. Migração nova `store/migrations/NNNN_nome.sql` com `ALTER TABLE listings ADD COLUMN ...`. Nunca edite migração antiga.
3. Acrescente o nome em `store/repo.py > _CAMPOS_DO_PORTAL`, se vier do portal.
4. Preencha no `normalize()` de cada coletor, com leitura tolerante (`_primeiro(...)`).
5. O teste `test_listings_tem_os_campos_do_modelo` falha até o banco e o modelo baterem.

## Novo botão (status) no Telegram

1. Acrescente a ação em `alertas.ACOES` (rótulo normal e ativo) e em `alertas.ROTULO_STATUS`.
2. `callback_data` segue `fb:<cluster>:<ação>`, com no máximo 64 bytes (`alertas.callback` confere).
3. `envio.processar_clique` já grava evento e edita a mensagem para qualquer ação de `ACOES`. Ações com passo extra (motivo, nota) precisam de um novo teclado: Fase 7.
4. Testes em `tests/test_alertas.py`.

## Mudar a mensagem do alerta

Edite `alertas.formatar`. O texto usa `parse_mode=HTML`: todo dado do portal passa por `html.escape`. Atualize `test_mensagem_no_formato_do_plano`.

## Novo comando do Telegram, novo motivo de descarte, novo item no resumo, prompt do LLM

Ainda não existem. As receitas entram nas Fases 6 e 7.
