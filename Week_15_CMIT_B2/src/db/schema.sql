-- RaftarExpress Lahore Last-Mile Logistics Platform: PostgreSQL + PostGIS Schema
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS hubs (
    hub_id          VARCHAR(16) PRIMARY KEY,
    name            VARCHAR(128) NOT NULL,
    area            VARCHAR(64) NOT NULL,
    capacity_riders INTEGER NOT NULL,
    lat             DOUBLE PRECISION NOT NULL,
    lon             DOUBLE PRECISION NOT NULL,
    h3_res8         VARCHAR(16) NOT NULL,
    h3_res9         VARCHAR(16) NOT NULL,
    geom            GEOMETRY(Point, 4326) NOT NULL
);

CREATE TABLE IF NOT EXISTS riders (
    rider_id        VARCHAR(16) PRIMARY KEY,
    home_hub_id     VARCHAR(16) REFERENCES hubs(hub_id),
    vehicle_type    VARCHAR(16) NOT NULL,
    shift           VARCHAR(16) NOT NULL,
    base_speed_kmh  DOUBLE PRECISION NOT NULL,
    lat             DOUBLE PRECISION NOT NULL,
    lon             DOUBLE PRECISION NOT NULL,
    h3_res8         VARCHAR(16) NOT NULL,
    h3_res9         VARCHAR(16) NOT NULL,
    geom            GEOMETRY(Point, 4326) NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    order_id            VARCHAR(20) PRIMARY KEY,
    order_ts            TIMESTAMP NOT NULL,
    sim_day             SMALLINT NOT NULL,
    hour                SMALLINT NOT NULL,
    hub_id              VARCHAR(16) REFERENCES hubs(hub_id),
    rider_id            VARCHAR(16) REFERENCES riders(rider_id),
    zone                VARCHAR(64) NOT NULL,
    lat                 DOUBLE PRECISION NOT NULL,
    lon                 DOUBLE PRECISION NOT NULL,
    h3_res8             VARCHAR(16) NOT NULL,
    straight_line_km    DOUBLE PRECISION NOT NULL,
    road_distance_km    DOUBLE PRECISION NOT NULL,
    eta_min             DOUBLE PRECISION NOT NULL,
    actual_delivery_min DOUBLE PRECISION NOT NULL,
    is_late             BOOLEAN NOT NULL,
    is_cod              BOOLEAN NOT NULL,
    order_value_pkr     DOUBLE PRECISION NOT NULL,
    is_cod_refused      BOOLEAN NOT NULL,
    is_rain_day         BOOLEAN NOT NULL,
    is_sale_day         BOOLEAN NOT NULL,
    is_ramadan          BOOLEAN NOT NULL,
    geom                GEOMETRY(Point, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_hubs_geom ON hubs USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_riders_geom ON riders USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_orders_geom ON orders USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_orders_h3_res8 ON orders (h3_res8);
CREATE INDEX IF NOT EXISTS idx_orders_ts ON orders (order_ts);
CREATE INDEX IF NOT EXISTS idx_orders_zone ON orders (zone);
CREATE INDEX IF NOT EXISTS idx_orders_hub_day ON orders (hub_id, sim_day);
