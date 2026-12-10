"""places.geojson을 PostgreSQL(PostGIS) places 테이블에 넣는다.

같은 id가 있으면 덮어쓰므로(upsert) 여러 번 돌려도 된다.
--prune을 주면 파일에 없는 id는 테이블에서 지운다.

사용:
  pip install "psycopg[binary]"
  docker compose up -d db
  python pipeline/load_places.py                     # api/data/places.geojson
  python pipeline/load_places.py path/to.geojson --prune

접속 정보는 DATABASE_URL 환경변수, 없으면 docker compose 기본값(localhost:5433).
"""
import argparse
import json
import os
import sys
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_GEOJSON = ROOT / "api" / "data" / "places.geojson"
INIT_SQL = ROOT / "db" / "init.sql"
DEFAULT_DB_URL = "postgresql://app:dev@localhost:5433/app"

COLUMNS = [
    "id", "name", "name_en", "category", "indoor", "address", "address_en", "access",
    "hours", "hours_confidence", "closed_rule", "holiday_closed",
    "cold_alert_hours", "season", "seat_type", "amenities", "capacity",
    "source", "raw_hours", "notes", "norm_method",
]
JSON_COLUMNS = {"hours", "cold_alert_hours", "season"}

UPSERT_SQL = f"""
INSERT INTO places ({", ".join(COLUMNS)}, geom, updated_at)
VALUES ({", ".join(["%s"] * len(COLUMNS))},
        ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, now())
ON CONFLICT (id) DO UPDATE SET
    {", ".join(f"{c} = EXCLUDED.{c}" for c in COLUMNS if c != "id")},
    geom = EXCLUDED.geom,
    updated_at = now()
"""


def to_row(feat: dict) -> tuple:
    p = feat["properties"]
    geom = feat.get("geometry") or {}
    if geom.get("type") != "Point":
        raise ValueError(f"{p.get('id')}: Point가 아님 ({geom.get('type')})")
    lon, lat = geom["coordinates"][:2]

    values = []
    for c in COLUMNS:
        v = p.get(c)
        if c in JSON_COLUMNS:
            v = Jsonb(v) if v is not None else None
        elif c == "amenities":
            v = v or []
        values.append(v)
    return (*values, lon, lat)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("geojson", nargs="?", type=Path, default=DEFAULT_GEOJSON)
    ap.add_argument("--db", default=os.environ.get("DATABASE_URL", DEFAULT_DB_URL))
    ap.add_argument("--prune", action="store_true", help="파일에 없는 id 삭제")
    ap.add_argument("--init", action="store_true", help="먼저 db/init.sql로 테이블을 만든다(쿠버네티스 Job용)")
    args = ap.parse_args()

    with open(args.geojson, encoding="utf-8") as f:
        features = json.load(f)["features"]

    rows, errors = [], []
    for feat in features:
        try:
            rows.append(to_row(feat))
        except (KeyError, ValueError, TypeError) as e:
            errors.append(str(e))
    if errors:
        print(f"변환 실패 {len(errors)}건, 중단:", *errors[:10], sep="\n  ", file=sys.stderr)
        return 1

    ids = [r[0] for r in rows]
    if len(ids) != len(set(ids)):
        print("중복 id가 있어 중단", file=sys.stderr)
        return 1

    if args.init:
        with psycopg.connect(args.db) as conn:
            conn.execute(INIT_SQL.read_text(encoding="utf-8"))
        print("init.sql 적용")

    # 한 트랜잭션: 중간에 실패하면 아무것도 바뀌지 않는다
    with psycopg.connect(args.db) as conn, conn.cursor() as cur:
        cur.executemany(UPSERT_SQL, rows)
        deleted = 0
        if args.prune:
            cur.execute("DELETE FROM places WHERE id <> ALL(%s)", (ids,))
            deleted = cur.rowcount
        cur.execute("SELECT count(*) FROM places")
        total = cur.fetchone()[0]

    print(f"upsert {len(rows)}건, 삭제 {deleted}건, 테이블 총 {total}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
