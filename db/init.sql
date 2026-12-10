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
    address_en       TEXT,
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

-- 12/10 추가: 이미 만든 DB에도 영어 주소 칸을 붙인다
ALTER TABLE places ADD COLUMN IF NOT EXISTS address_en TEXT;

-- 반경 조회(ST_DWithin)용 공간 인덱스
CREATE INDEX IF NOT EXISTS places_geom_idx ON places USING GIST (geom);

-- 공휴일(F-05). pipeline/fetch_holidays.py가 특일 정보 API로 채운다
CREATE TABLE IF NOT EXISTS holidays (
    date       DATE PRIMARY KEY,
    name       TEXT NOT NULL,
    fetched_at TIMESTAMPTZ DEFAULT now()
);

-- 기상특보 상태(F-05). pipeline/fetch_alerts.py가 채운다
CREATE TABLE IF NOT EXISTS weather_alerts (
    key        TEXT PRIMARY KEY,
    active     BOOLEAN NOT NULL,
    detail     TEXT,
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- 이벤트 로그(F-09). POST /v1/events가 채운다. 좌표·입력 글자·IP는 저장하지 않는다
CREATE TABLE IF NOT EXISTS events (
    id         BIGSERIAL PRIMARY KEY,
    name       TEXT NOT NULL,
    session_id TEXT NOT NULL,
    place_id   TEXT,
    props      JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS events_name_time_idx ON events (name, created_at);
