BEGIN;

ALTER TABLE documents ADD COLUMN IF NOT EXISTS content_sha256 TEXT
    CHECK (content_sha256 IS NULL OR content_sha256 ~ '^[a-f0-9]{64}$');

CREATE OR REPLACE FUNCTION protect_document_digest() RETURNS trigger AS $$
BEGIN
    IF NEW.content_sha256 IS DISTINCT FROM OLD.content_sha256 THEN
        RAISE EXCEPTION 'original document digest is immutable';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS protect_document_digest ON documents;
CREATE TRIGGER protect_document_digest BEFORE UPDATE ON documents
FOR EACH ROW EXECUTE FUNCTION protect_document_digest();

INSERT INTO schema_migrations(version) VALUES ('004_document_integrity') ON CONFLICT DO NOTHING;
COMMIT;
