"""Load hubs, riders, and 60-day orders into PostgreSQL+PostGIS (with DuckDB fallback)."""

from __future__ import annotations

import io
from pathlib import Path

from urllib.parse import urlparse

import duckdb
import pandas as pd
import psycopg2

from src.config import DATA_DIR, DATABASE_URL

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def _ensure_database_exists(database_url: str) -> None:
    parsed = urlparse(database_url)
    db_name = parsed.path.lstrip("/") or "raftar_logistics"
    admin_url = database_url.rsplit("/", 1)[0] + "/postgres"
    aconn = psycopg2.connect(admin_url, connect_timeout=5)
    aconn.autocommit = True
    with aconn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
        if not cur.fetchone():
            cur.execute(f'CREATE DATABASE "{db_name}"')
    aconn.close()


def _copy_df_to_postgres(conn, df: pd.DataFrame, table: str, cols: list[str]) -> None:
    buf = io.StringIO()
    df[cols].to_csv(buf, index=False, header=False)
    buf.seek(0)
    with conn.cursor() as cur:
        cur.copy_expert(
            f"COPY {table} ({', '.join(cols)}) FROM STDIN WITH (FORMAT CSV)",
            buf,
        )


def load_to_postgis_or_duckdb(
    orders_df: pd.DataFrame,
    riders_df: pd.DataFrame,
    hubs_df: pd.DataFrame,
    database_url: str = DATABASE_URL,
) -> dict:
    """Attempt PostgreSQL+PostGIS load; fall back to local DuckDB if Postgres/PostGIS is unavailable."""
    try:
        _ensure_database_exists(database_url)
        conn = psycopg2.connect(database_url, connect_timeout=5)
        conn.autocommit = False
        with conn.cursor() as cur:
            cur.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
            cur.execute("TRUNCATE TABLE orders, riders, hubs CASCADE;")

        # Add WKT geom for PostGIS COPY
        h = hubs_df.copy()
        h["geom"] = [f"SRID=4326;POINT({lo} {la})" for la, lo in zip(h["lat"], h["lon"])]
        _copy_df_to_postgres(conn, h, "hubs", ["hub_id", "name", "area", "capacity_riders", "lat", "lon", "h3_res8", "h3_res9", "geom"])

        r = riders_df.copy()
        r["geom"] = [f"SRID=4326;POINT({lo} {la})" for la, lo in zip(r["lat"], r["lon"])]
        _copy_df_to_postgres(conn, r, "riders", ["rider_id", "home_hub_id", "vehicle_type", "shift", "base_speed_kmh", "lat", "lon", "h3_res8", "h3_res9", "geom"])

        o = orders_df.copy()
        o["geom"] = [f"SRID=4326;POINT({lo} {la})" for la, lo in zip(o["lat"], o["lon"])]
        _copy_df_to_postgres(
            conn,
            o,
            "orders",
            [
                "order_id", "order_ts", "sim_day", "hour", "hub_id", "rider_id", "zone",
                "lat", "lon", "h3_res8", "straight_line_km", "road_distance_km",
                "eta_min", "actual_delivery_min", "is_late", "is_cod", "order_value_pkr",
                "is_cod_refused", "is_rain_day", "is_sale_day", "is_ramadan", "geom",
            ],
        )
        conn.commit()
        conn.close()
        return {"backend": "postgresql_postgis", "orders_loaded": len(orders_df), "riders_loaded": len(riders_df), "hubs_loaded": len(hubs_df)}
    except Exception as exc:
        # Local DuckDB persistence so analytical SQL queries still work locally
        db_path = DATA_DIR / "raftar.duckdb"
        dconn = duckdb.connect(str(db_path))
        dconn.execute("CREATE OR REPLACE TABLE hubs AS SELECT * FROM hubs_df")
        dconn.execute("CREATE OR REPLACE TABLE riders AS SELECT * FROM riders_df")
        dconn.execute("CREATE OR REPLACE TABLE orders AS SELECT * FROM orders_df")
        dconn.close()
        return {
            "backend": "duckdb_fallback",
            "reason": str(exc),
            "db_path": str(db_path),
            "orders_loaded": len(orders_df),
            "riders_loaded": len(riders_df),
            "hubs_loaded": len(hubs_df),
        }
