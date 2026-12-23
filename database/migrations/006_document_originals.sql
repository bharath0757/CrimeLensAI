BEGIN;

CREATE TABLE IF NOT EXISTS document_originals (
    document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
    content BYTEA NOT NULL
);

INSERT INTO schema_migrations(version) VALUES ('006_document_originals') ON CONFLICT DO NOTHING;
COMMIT;
