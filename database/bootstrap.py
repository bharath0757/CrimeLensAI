"""Concurrent-safe schema migration, account provisioning and optional synthetic seed."""

import os
import re
import subprocess

import bcrypt
import psycopg2
from psycopg2.extensions import parse_dsn

EXPECTED_MIGRATIONS = {
    "001_audit_outbox",
    "002_structured_ingestion",
    "003_runtime_roles",
    "004_multisource_ingestion",
    "005_anomaly_alerts",
    "004_document_integrity",
    "006_document_originals",
}


def required(name: str) -> str:
    value = os.getenv(name, "")
    if not value:
        raise RuntimeError(f"{name} is required")
    return value


def validate_password(name: str) -> str:
    value = required(name)
    if len(value) < 12 or len(value.encode()) > 72:
        raise RuntimeError(f"{name} must contain 12 to 72 UTF-8 bytes")
    return value


def psql_environment(database_url: str) -> dict[str, str]:
    """Give psql the same database used by psycopg2 without exposing its URL."""
    environment = os.environ.copy()
    if not database_url:
        return environment
    parameters = parse_dsn(database_url)
    mapping = {
        "host": "PGHOST",
        "hostaddr": "PGHOSTADDR",
        "port": "PGPORT",
        "dbname": "PGDATABASE",
        "user": "PGUSER",
        "password": "PGPASSWORD",
        "sslmode": "PGSSLMODE",
        "sslrootcert": "PGSSLROOTCERT",
        "options": "PGOPTIONS",
    }
    for source, target in mapping.items():
        if parameters.get(source):
            environment[target] = parameters[source]
    environment.setdefault("PGCONNECT_TIMEOUT", "15")
    return environment


def run_psql(path: str, database_url: str, *variables: str) -> None:
    command = ["psql", "--no-psqlrc", "--echo-errors", "--set", "ON_ERROR_STOP=1"]
    for variable in variables:
        command.extend(["--set", variable])
    command.extend(["--file", path])
    subprocess.run(command, check=True, env=psql_environment(database_url))


def missing_migrations(connection) -> set[str]:
    with connection.cursor() as cursor:
        cursor.execute("SELECT to_regclass('public.schema_migrations')")
        if cursor.fetchone()[0] is None:
            return EXPECTED_MIGRATIONS
        cursor.execute("SELECT version FROM public.schema_migrations")
        applied = {row[0] for row in cursor.fetchall()}
    return EXPECTED_MIGRATIONS - applied


def configure_accounts(connection, admin: tuple[str, str] | None) -> None:
    api_password = validate_password("API_DATABASE_PASSWORD")
    ledger_password = validate_password("LEDGER_DATABASE_PASSWORD")
    for name, value in (("API_DATABASE_PASSWORD", api_password), ("LEDGER_DATABASE_PASSWORD", ledger_password)):
        if len(value) < 32 or any(character.isspace() or character == "\x00" for character in value):
            raise RuntimeError(f"{name} must contain 32 to 72 non-whitespace characters")
    with connection.cursor() as cursor:
        for role, password in (("crimelens_api", api_password), ("crimelens_ledger", ledger_password)):
            cursor.execute(
                "SELECT rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls) "
                "FROM pg_roles WHERE rolname=%s",
                (role,),
            )
            existing = cursor.fetchone()
            if existing is None:
                cursor.execute("SELECT rolcreaterole OR rolsuper FROM pg_roles WHERE rolname=current_user")
                if not cursor.fetchone()[0]:
                    raise RuntimeError("The migration database user requires CREATEROLE to create the runtime roles")
                # Defaults are unprivileged. Managed PostgreSQL does not grant superuser permissions.
                cursor.execute(f'CREATE ROLE "{role}" LOGIN PASSWORD %s', (password,))
            elif existing[0]:
                cursor.execute(f'ALTER ROLE "{role}" PASSWORD %s', (password,))
            else:
                raise RuntimeError(f"Existing runtime role {role} must be an unprivileged login")
        cursor.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        cursor.execute("GRANT USAGE ON SCHEMA public TO crimelens_api,crimelens_ledger")
        cursor.execute("GRANT SELECT,INSERT,UPDATE,DELETE ON users,cases,documents,entities,relationships,cdr_records,transactions,multisource_records TO crimelens_api")
        cursor.execute("GRANT SELECT,INSERT ON document_originals TO crimelens_api")
        cursor.execute("GRANT SELECT,INSERT,UPDATE ON anomaly_alerts TO crimelens_api")
        cursor.execute("GRANT SELECT,INSERT,UPDATE ON audit_outbox,ingestion_batches TO crimelens_api")
        cursor.execute("GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO crimelens_api")
        cursor.execute("GRANT SELECT,INSERT ON ledger_entries TO crimelens_ledger")
        cursor.execute("GRANT SELECT,UPDATE ON ledger_head TO crimelens_ledger")
        cursor.execute("GRANT SELECT ON schema_migrations TO crimelens_api,crimelens_ledger")
        cursor.execute(
            "UPDATE users SET is_active=FALSE,password_hash='!',updated_at=NOW() "
            "WHERE id='user-admin-001' AND (is_active OR password_hash <> '!')"
        )
        if admin is None:
            cursor.execute(
                "UPDATE users SET is_active=FALSE,password_hash='!',updated_at=NOW() "
                "WHERE role='ADMIN' AND (is_active OR password_hash <> '!')"
            )
            return
        admin_email, admin_password = admin
        cursor.execute("SELECT password_hash FROM users WHERE id='deployment-admin'")
        existing = cursor.fetchone()
        if existing and existing[0] != "!" and bcrypt.checkpw(admin_password.encode(), existing[0].encode()):
            password_hash = existing[0]
        else:
            password_hash = bcrypt.hashpw(admin_password.encode(), bcrypt.gensalt()).decode()
        cursor.execute("""INSERT INTO users(id,email,password_hash,full_name,role,badge_number,agency)
            VALUES ('deployment-admin',%s,%s,'Deployment Administrator','ADMIN','DEPLOY-ADMIN','Configured deployment')
            ON CONFLICT(id) DO UPDATE SET email=EXCLUDED.email,password_hash=EXCLUDED.password_hash,
                role='ADMIN',is_active=TRUE,updated_at=NOW()
            WHERE (users.email,users.password_hash,users.role,users.is_active)
                IS DISTINCT FROM (EXCLUDED.email,EXCLUDED.password_hash,EXCLUDED.role,TRUE)""",
            (admin_email, password_hash))


def main() -> None:
    public_demo = os.getenv("PUBLIC_DEMO", "false").lower() == "true"
    admin = None
    if not public_demo:
        admin_email = required("BOOTSTRAP_ADMIN_EMAIL").strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", admin_email):
            raise RuntimeError("BOOTSTRAP_ADMIN_EMAIL must be a valid email address")
        admin = (admin_email, validate_password("BOOTSTRAP_ADMIN_PASSWORD"))
    seed = os.getenv("SEED_SYNTHETIC", "false").lower() == "true"
    if (seed or public_demo) and os.getenv("ALLOW_DEMO_SEED", "false").lower() != "true":
        raise RuntimeError("Synthetic demo seeding also requires ALLOW_DEMO_SEED=true")
    migration_url = os.getenv("MIGRATION_DATABASE_URL", "").strip()
    connection = psycopg2.connect(migration_url, connect_timeout=15)
    connection.autocommit = True
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_lock(26189,42)")
            cursor.execute("SELECT current_database()")
            database_name = cursor.fetchone()[0]
        print(f"Connected to PostgreSQL database {database_name}; checking schema migrations", flush=True)
        if missing_migrations(connection):
            run_psql("/database/bootstrap.sql", migration_url, "seed_synthetic=false")
            missing = missing_migrations(connection)
            if missing:
                raise RuntimeError(f"Migration failed: missing versions {sorted(missing)}")
        connection.autocommit = False
        with connection:
            configure_accounts(connection, admin)
        if seed:
            run_psql("/database/seed.sql", migration_url)
        elif public_demo:
            run_psql("/database/demo_accounts.sql", migration_url)
        print("Schema migrations and deployment bootstrap completed successfully", flush=True)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
