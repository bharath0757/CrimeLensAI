\set ON_ERROR_STOP on
\ir schema.sql
\ir migrations/001_audit_outbox.sql
\ir migrations/002_structured_ingestion.sql
\ir migrations/003_runtime_roles.sql
\ir migrations/004_multisource_ingestion.sql
\ir migrations/005_anomaly_alerts.sql
\ir migrations/004_document_integrity.sql
\ir migrations/006_document_originals.sql
\if :{?seed_synthetic}
\else
\set seed_synthetic false
\endif
\if :seed_synthetic
\ir seed.sql
\endif
