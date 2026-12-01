-- 12/3 작업: places.geojson을 이 테이블로 옮긴다
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS places (
    id               TEXT PRIMARY KEY,
    name             TEXT NOT NULL,
    name_en          TEXT,
    category         TEXT NOT NULL,
    indoor           BOOLEAN NOT NULL,
    geom             GEOGRAPHY(Point, 4326) NOT NULL,
    address          TEXT,
    access           TEXT,
    hours            JSONB,
    hours_confidence TEXT,
    closed_rule      TEXT,
    holiday_closed   BOOLEAN,
    cold_alert_hours JSONB,
    season           JSONB,
    seat_type        TEXT,
    amenities        TEXT[] DEFAULT '{}',
    capacity         INTEGER,
    source           TEXT,
    raw_hours        TEXT,
    notes            TEXT,
    norm_method      TEXT,
    updated_at       TIMESTAMPTZ DEFAULT now()
);

-- 반경 조회(ST_DWithin)용 공간 인덱스
CREATE INDEX IF NOT EXISTS places_geom_idx ON places USING GIST (geom);
