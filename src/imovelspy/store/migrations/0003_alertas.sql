-- 0003: fila de alertas (Fase 3).

-- Qual anúncio do cluster o alerta mostra, quando entrou na fila e o último erro de envio.
ALTER TABLE alerts ADD COLUMN listing_id TEXT REFERENCES listings(id);
ALTER TABLE alerts ADD COLUMN criado_em TEXT;
ALTER TABLE alerts ADD COLUMN erro TEXT;

-- "Nenhum anúncio é alertado duas vezes": no máximo um alerta "novo" por cluster.
-- (Queda de preço, na Fase 5, pode repetir: o índice é parcial.)
CREATE UNIQUE INDEX idx_alerts_novo_unico ON alerts(cluster_id) WHERE tipo = 'novo';
CREATE INDEX idx_alerts_pendentes ON alerts(enviado_em);
