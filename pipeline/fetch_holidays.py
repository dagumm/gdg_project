"""특일 정보 API(getRestDeInfo)로 공휴일을 받아 holidays 테이블에 넣는다.

올해와 내년(기본) 12개월을 모두 받은 뒤 한 트랜잭션으로 바꿔 넣는다.
한 달이라도 받지 못하면 DB는 건드리지 않는다. 그래서 API가 실패해도 마지막으로 저장된 공휴일이 남는다.

사용:
  python pipeline/fetch_holidays.py            # 올해, 내년
  python pipeline/fetch_holidays.py 2026 2027

키는 DATA_GO_KR_KEY 환경변수, 없으면 저장소 루트 .env에서 읽는다(디코딩 키).
"""
import os
import sys
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
URL = "https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService/getRestDeInfo"
DEFAULT_DB_URL = "postgresql://app:dev@localhost:5433/app"

CREATE_SQL = """
CREATE TABLE IF NOT EXISTS holidays (
    date       DATE PRIMARY KEY,
    name       TEXT NOT NULL,
    fetched_at TIMESTAMPTZ DEFAULT now()
)
"""


def read_key() -> str:
    key = os.environ.get("DATA_GO_KR_KEY")
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("DATA_GO_KR_KEY="):
                key = line.split("=", 1)[1].strip()
    if not key:
        sys.exit("DATA_GO_KR_KEY가 없습니다. .env에 넣어 주세요.")
    return key


def parse_items(body: dict) -> list[tuple[date, str]]:
    """응답 JSON에서 (날짜, 이름) 목록을 뽑는다. item이 하나면 dict, 없으면 빈 문자열로 온다."""
    header = body["response"]["header"]
    if header.get("resultCode") != "00":
        raise RuntimeError(f"API 오류: {header}")
    items = body["response"]["body"].get("items") or {}
    item = items.get("item", []) if isinstance(items, dict) else []
    if isinstance(item, dict):
        item = [item]
    out = []
    for it in item:
        if it.get("isHoliday") != "Y":
            continue
        s = str(it["locdate"])
        out.append((date(int(s[:4]), int(s[4:6]), int(s[6:])), it["dateName"]))
    return out


def fetch_year(year: int, key: str) -> list[tuple[date, str]]:
    rows = []
    for month in range(1, 13):
        params = {"serviceKey": key, "solYear": year, "solMonth": f"{month:02d}", "_type": "json", "numOfRows": 50}
        r = requests.get(URL, params=params, timeout=10)
        r.raise_for_status()
        rows += parse_items(r.json())
    return rows


def save(years: list[int], rows: list[tuple[date, str]], db_url: str) -> None:
    import psycopg

    with psycopg.connect(db_url) as conn:  # with 블록이 끝나면 커밋, 예외면 롤백
        conn.execute(CREATE_SQL)
        for y in years:
            conn.execute("DELETE FROM holidays WHERE date >= %s AND date < %s", (date(y, 1, 1), date(y + 1, 1, 1)))
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO holidays (date, name) VALUES (%s, %s) ON CONFLICT (date) DO UPDATE SET name = EXCLUDED.name, fetched_at = now()",
                rows,
            )


def main() -> None:
    years = [int(a) for a in sys.argv[1:]] or [date.today().year, date.today().year + 1]
    key = read_key()
    try:
        rows = [r for y in years for r in fetch_year(y, key)]
    except Exception as e:
        msg = str(e).replace(key, "***")  # 오류 메시지에 키가 찍히지 않게
        sys.exit(f"공휴일을 받지 못해 DB를 그대로 둡니다: {type(e).__name__}: {msg[:300]}")
    save(years, rows, os.environ.get("DATABASE_URL", DEFAULT_DB_URL))
    print(f"{years}: 공휴일 {len(rows)}일 저장")
    for d, name in sorted(rows):
        print(" ", d, name)


if __name__ == "__main__":
    main()
