"""Create the local PostgreSQL database, schema, and Row-Level Security (RLS) policies."""

import sys
from pathlib import Path
from urllib.parse import quote_plus

import psycopg
from psycopg import sql
from dotenv import dotenv_values
from sqlalchemy import text

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))


def main() -> None:
    env_path = ROOT / ".env"
    env = dotenv_values(env_path)
    pg_user = env.get("POSTGRES_USER") or "postgres"
    pg_pass = env.get("POSTGRES_PASSWORD") or ""
    pg_db = env.get("POSTGRES_DB") or "shoppulse"

    if not pg_pass or "replace-with" in pg_pass:
        raise SystemExit("Please set a real POSTGRES_PASSWORD in .env first.")

    # Connect to default 'postgres' DB (try configured user first, then 'postgres' superuser)
    conn = None
    for try_user in dict.fromkeys([pg_user, "postgres"]):
        try:
            conn = psycopg.connect(
                host="localhost",
                port=5432,
                dbname="postgres",
                user=try_user,
                password=pg_pass,
                autocommit=True,
            )
            break
        except psycopg.OperationalError:
            continue

    if conn is None:
        raise SystemExit(
            "Could not connect to PostgreSQL on localhost:5432. "
            "Check that the PostgreSQL service is running and POSTGRES_PASSWORD in .env matches."
        )

    with conn:
        with conn.cursor() as cur:
            if pg_user != "postgres":
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (pg_user,))
                if cur.fetchone() is None:
                    cur.execute(
                        sql.SQL("CREATE ROLE {} WITH LOGIN PASSWORD {}").format(
                            sql.Identifier(pg_user), sql.Literal(pg_pass)
                        )
                    )
                    print(f"[OK] Created role '{pg_user}'")

            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (pg_db,))
            if cur.fetchone() is None:
                cur.execute(f'CREATE DATABASE "{pg_db}" OWNER "{pg_user}"')
                print(f"[OK] Created database '{pg_db}'")
            else:
                print(f"[OK] Database '{pg_db}' already exists")

    # Update DATABASE_URL in .env cleanly
    db_url = f"postgresql+psycopg://{quote_plus(pg_user)}:{quote_plus(pg_pass)}@localhost:5432/{pg_db}"
    lines = env_path.read_text(encoding="utf-8").splitlines()
    updated_lines = []
    replaced = False
    for ln in lines:
        if ln.startswith("DATABASE_URL="):
            updated_lines.append(f"DATABASE_URL={db_url}")
            replaced = True
        else:
            updated_lines.append(ln)
    if not replaced:
        updated_lines.append(f"DATABASE_URL={db_url}")
    env_path.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")
    print("[OK] Updated DATABASE_URL in .env to PostgreSQL")

    # Create tables and apply RLS policies
    from app.database import Base, engine
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    rls_sql = (ROOT / "backend" / "init_rls.sql").read_text(encoding="utf-8")
    tenant_tables = [
        "memberships",
        "onboarding_sessions",
        "products",
        "customers",
        "sales",
        "sale_items",
        "bills",
    ]
    with engine.begin() as db_conn:
        db_conn.execute(text(rls_sql))
        for tbl in tenant_tables:
            db_conn.execute(text("SELECT enable_tenant_rls(:tbl)"), {"tbl": tbl})
    print(f"[OK] Schema created and PostgreSQL RLS enabled on {len(tenant_tables)} tables.")


if __name__ == "__main__":
    main()
