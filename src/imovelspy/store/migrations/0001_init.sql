-- 0001: todas as tabelas de plano/01-arquitetura.md.
-- Datas em TEXT ISO 8601 (UTC). Booleanos em INTEGER 0/1. Listas em TEXT JSON.

CREATE TABLE clusters (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_principal TEXT,
    criado_em         TEXT NOT NULL
);

CREATE TABLE listings (
    id              TEXT PRIMARY KEY,          -- "<portal>:<id_portal>"
    portal          TEXT NOT NULL,
    url             TEXT NOT NULL,
    titulo          TEXT,
    bairro          TEXT,
    bairro_norm     TEXT,
    lat             REAL,
    lon             REAL,
    preco           REAL,
    condominio      REAL,
    iptu            REAL,
    area_m2         REAL,
    quartos         INTEGER,
    banheiros       INTEGER,
    vagas           INTEGER,
    elevador        INTEGER,
    descricao       TEXT,
    fotos           TEXT NOT NULL DEFAULT '[]',
    anunciante_tipo TEXT NOT NULL DEFAULT 'desconhecido'
                    CHECK (anunciante_tipo IN ('imobiliaria', 'particular', 'desconhecido')),
    first_seen      TEXT NOT NULL,
    last_seen       TEXT NOT NULL,
    ativo           INTEGER NOT NULL DEFAULT 1,
    cluster_id      INTEGER REFERENCES clusters(id)
);
CREATE INDEX idx_listings_portal ON listings(portal);
CREATE INDEX idx_listings_bairro_norm ON listings(bairro_norm);
CREATE INDEX idx_listings_cluster ON listings(cluster_id);

CREATE TABLE price_history (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id TEXT NOT NULL REFERENCES listings(id),
    preco      REAL NOT NULL,
    visto_em   TEXT NOT NULL
);
CREATE INDEX idx_price_history_listing ON price_history(listing_id, visto_em);

CREATE TABLE bairro_stats (
    bairro_norm  TEXT PRIMARY KEY,
    mediana_m2   REAL,
    n            INTEGER NOT NULL,
    calculado_em TEXT NOT NULL
);

CREATE TABLE scores (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    cluster_id    INTEGER NOT NULL REFERENCES clusters(id),
    nota          REAL,
    motivos       TEXT NOT NULL DEFAULT '[]',
    riscos        TEXT NOT NULL DEFAULT '[]',
    modelo        TEXT,
    prompt_versao TEXT,
    criado_em     TEXT NOT NULL
);
CREATE INDEX idx_scores_cluster ON scores(cluster_id);

CREATE TABLE alerts (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    cluster_id          INTEGER NOT NULL REFERENCES clusters(id),
    tipo                TEXT NOT NULL,          -- novo, queda_preco
    telegram_message_id INTEGER,
    enviado_em          TEXT
);
CREATE INDEX idx_alerts_cluster ON alerts(cluster_id, tipo);

CREATE TABLE user_status (
    cluster_id    INTEGER PRIMARY KEY REFERENCES clusters(id),
    status        TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);

CREATE TABLE feedback_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    cluster_id  INTEGER NOT NULL REFERENCES clusters(id),
    de          TEXT,
    para        TEXT,
    motivo      TEXT,
    nota_visita REAL,
    texto       TEXT,
    criado_em   TEXT NOT NULL
);
CREATE INDEX idx_feedback_cluster ON feedback_events(cluster_id);

-- Uma linha por passada de coleta em um portal.
-- requisicoes/carga_inicial: base do teto diário (CLAUDE.md).
-- bloqueio: "403", "429" ou "captcha"; suspende o portal por suspensao_bloqueio_h.
CREATE TABLE source_runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    portal        TEXT NOT NULL,
    inicio        TEXT NOT NULL,
    fim           TEXT,
    itens         INTEGER NOT NULL DEFAULT 0,
    novos         INTEGER NOT NULL DEFAULT 0,
    requisicoes   INTEGER NOT NULL DEFAULT 0,
    carga_inicial INTEGER NOT NULL DEFAULT 0,
    bloqueio      TEXT,
    erro          TEXT
);
CREATE INDEX idx_source_runs_portal ON source_runs(portal, inicio);
