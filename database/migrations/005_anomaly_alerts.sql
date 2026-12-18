BEGIN;
CREATE TABLE IF NOT EXISTS anomaly_alerts (
    id text PRIMARY KEY,
    case_ids text[] NOT NULL CHECK (cardinality(case_ids) > 0),
    finding jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    status text NOT NULL DEFAULT 'NEW' CHECK (status IN ('NEW','ACKNOWLEDGED'))
);
INSERT INTO schema_migrations(version) VALUES ('005_anomaly_alerts') ON CONFLICT DO NOTHING;
COMMIT;
