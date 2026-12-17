BEGIN;

ALTER TABLE ingestion_batches DROP CONSTRAINT IF EXISTS ingestion_batches_kind_check;
ALTER TABLE ingestion_batches
    ADD CONSTRAINT ingestion_batches_kind_check
    CHECK (kind IN ('cdr', 'transactions', 'criminal_history', 'surveillance', 'social_media', 'intelligence'));

CREATE TABLE IF NOT EXISTS multisource_records (
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('criminal_history', 'surveillance', 'social_media', 'intelligence')),
    record_id TEXT NOT NULL,
    source TEXT NOT NULL,
    target TEXT NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (case_id, kind, record_id)
);
CREATE INDEX IF NOT EXISTS multisource_records_case_kind_idx ON multisource_records(case_id, kind);

DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'crimelens_api') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON multisource_records TO crimelens_api;
    END IF;
END; $$;

INSERT INTO schema_migrations(version) VALUES ('004_multisource_ingestion') ON CONFLICT DO NOTHING;

COMMIT;
