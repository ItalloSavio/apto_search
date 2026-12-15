-- 0002: dados para desativar anúncio que saiu da busca (ADR 0003) e marcar dry-run.

-- Data de publicação no portal (a busca é ordenada por ela).
ALTER TABLE listings ADD COLUMN publicado_em TEXT;
-- Rodadas seguidas em que o anúncio deveria ter aparecido e não apareceu.
ALTER TABLE listings ADD COLUMN rodadas_ausente INTEGER NOT NULL DEFAULT 0;
CREATE INDEX idx_listings_publicado ON listings(portal, publicado_em);

-- Rodada de teste (scrape --dry-run): faz requisição de verdade, não grava anúncios.
ALTER TABLE source_runs ADD COLUMN dry_run INTEGER NOT NULL DEFAULT 0;
