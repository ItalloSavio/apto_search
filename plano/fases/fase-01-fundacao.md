# Fase 1 — Fundação

**Objetivo:** repositório pronto para crescer: pacote `imovelspy`, config, banco, testes e CLI rodando, ainda sem coletor real.

## Atuação do Claude Code

1. `pyproject.toml` com `uv`: dependências `curl_cffi`, `pydantic`, `pyyaml`, `fastapi`, `uvicorn`, `typer`; dev: `pytest`, `ruff`.
2. Estrutura de pastas de `01-arquitetura.md`.
3. `models.py`: `Listing` (todos os campos da tabela `listings`), `BuscaConfig` (espelho de `config/busca.yaml`), `SourceRun`.
4. `config/busca.yaml` com os filtros de `00-contexto-e-decisoes.md` e os limites de coleta do `CLAUDE.md` (páginas por rodada, carga inicial, pausas, teto diário, suspensão de 24 h), e um loader que valida com pydantic.
5. `store/db.py`: criação do SQLite em `data/apto.db` com migrações numeradas simples (`migrations/0001_init.sql`); todas as tabelas de `01-arquitetura.md` já criadas.
6. `sites/base.py`: classe abstrata `Site` com `name`, `search(busca) -> list[dict]`, `normalize(raw) -> Listing`.
7. `http.py`: sessão `curl_cffi` com impersonate Chrome, pausas e teto diário lidos do config, retry com backoff só para erros de rede. 403/429/captcha levanta um erro próprio (`PortalBloqueou`) que suspende o portal; nunca retry.
8. `cli.py` com Typer: `imovelspy scrape --site X --dry-run`, `imovelspy run`, `imovelspy serve`, `imovelspy db init`.
9. `api.py` com `/health` funcionando.
10. `.env.example` (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `LLM_PROVIDER`, `LLM_API_KEY`, `IMOVELSPY_PORT=8787`), `.gitignore` com `data/` e `.env`.
11. Testes: loader de config, criação do banco, `/health`.

## Critérios de aceite

- [ ] `uv run imovelspy db init` cria o banco com todas as tabelas.
- [ ] `uv run imovelspy serve` sobe e `GET /health` responde.
- [ ] `uv run pytest` e `uv run ruff check` passam.
- [ ] `docs/operacao.md` explica instalar e subir; `docs/arquitetura.md` e `docs/processo.md` têm o esqueleto; `docs/story.md` tem a Fase 1.
