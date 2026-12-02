"""기상청 기상특보 조회서비스로 한파특보 발효 여부를 받아 weather_alerts 테이블에 넣는다(F-05).

성북구·동대문구는 특보구역 '서울동북권'이다. 특보현황 문장에서 한파주의보·경보 줄에
서울(전체) 또는 서울동북권이 있으면 발효 중으로 본다.

사용:
  python pipeline/fetch_alerts.py                # 받아서 DB에 저장
  python pipeline/fetch_alerts.py --probe        # API 응답 모양 확인(키는 가려서 출력)
  python pipeline/fetch_alerts.py --set on       # 시연·테스트용으로 직접 켜기(off로 끄기)

API를 받지 못하면 DB를 건드리지 않는다(마지막 값 유지).
"""
import argparse
import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://apis.data.go.kr/1360000/WthrWrnInfoService"
DEFAULT_DB_URL = "postgresql://app:dev@localhost:5433/app"
KEY = "cold_wave_seoul"
STN_SEOUL = "109"  # 수도권기상청(서울·인천·경기)

CREATE_SQL = """
CREATE TABLE IF NOT EXISTS weather_alerts (
    key        TEXT PRIMARY KEY,
    active     BOOLEAN NOT NULL,
    detail     TEXT,
    updated_at TIMESTAMPTZ DEFAULT now()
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


def cold_wave_in_seoul_northeast(status_text: str) -> bool:
    """특보현황 문장에서 한파 특보가 서울(전체) 또는 서울동북권에 걸려 있는지 본다.

    예: "o 한파경보 : 서울(동북권, 서북권), 경기도(...)"  → True
        "o 한파주의보 : 서울동남권, 인천"                   → False
    """
    for line in re.split(r"[\r\n]+|(?=o\s)", status_text or ""):
        if "한파" not in line or ("주의보" not in line and "경보" not in line):
            continue
        body = line.split(":", 1)[1] if ":" in line else line
        m = re.search(r"서울(?:특별시)?\s*(\(([^)]*)\))?", body)
        if not m:
            if "서울동북권" in body or "서울 동북권" in body:
                return True
            continue
        inner = m.group(2)
        if inner is None or "동북" in inner:
            # 괄호 없이 "서울"만 있으면 서울 전체, 괄호 안에 동북권이 있으면 해당
            after = body[m.end():m.end() + 6]
            if inner is None and after.startswith(("동남", "서남", "서북")):
                continue
            return True
        if "서울동북권" in body:
            return True
    return False


def call(op: str, key: str, **params) -> dict:
    p = {"serviceKey": key, "dataType": "JSON", "pageNo": 1, "numOfRows": 50, **params}
    r = requests.get(f"{BASE}/{op}", params=p, timeout=10)
    r.raise_for_status()
    return r.json()


def latest_status(body: dict) -> tuple[str, int] | None:
    """getWthrWrnMsg 응답에서 가장 최근 통보문의 특보 발효현황(t6)과 발표시각을 꺼낸다.

    통보문이 하나면 item이 dict, 없으면 items가 빈 문자열로 온다.
    """
    header = body["response"]["header"]
    if header.get("resultCode") == "03":  # NO_DATA
        return None
    if header.get("resultCode") != "00":
        raise RuntimeError(f"API 오류: {header}")
    items = body["response"]["body"].get("items") or {}
    item = items.get("item", []) if isinstance(items, dict) else []
    if isinstance(item, dict):
        item = [item]
    if not item:
        return None
    latest = max(item, key=lambda it: (int(it.get("tmFc", 0)), int(it.get("tmSeq", 0))))
    return latest.get("t6") or "", int(latest.get("tmFc", 0))


def fetch_status(key: str) -> tuple[str, int] | None:
    """최근 6일 안의 마지막 통보문 기준 발효현황(API 최대 조회 기간이 6일). 없으면 None."""
    today = date.today()
    body = call(
        "getWthrWrnMsg", key, stnId=STN_SEOUL,
        fromTmFc=(today - timedelta(days=6)).strftime("%Y%m%d"), toTmFc=today.strftime("%Y%m%d"),
    )
    return latest_status(body)


def probe(key: str) -> None:
    """어떤 오퍼레이션이 어떤 모양으로 응답하는지 보여 준다. 출력에서 키는 가린다."""
    today = date.today()
    frm = (today - timedelta(days=3)).strftime("%Y%m%d")
    to = today.strftime("%Y%m%d")
    for op, params in [
        ("getPwnStatus", {}),
        ("getWthrWrnList", {"stnId": STN_SEOUL, "fromTmFc": frm, "toTmFc": to}),
        ("getWthrWrnMsg", {"stnId": STN_SEOUL, "fromTmFc": frm, "toTmFc": to}),
    ]:
        print(f"===== {op} =====")
        try:
            text = json.dumps(call(op, key, **params), ensure_ascii=False, indent=1)
        except Exception as e:
            text = f"실패: {type(e).__name__}: {e}"
        print(text.replace(key, "***")[:2500])


def save(active: bool, detail: str, db_url: str) -> None:
    import psycopg

    with psycopg.connect(db_url) as conn:
        conn.execute(CREATE_SQL)
        conn.execute(
            "INSERT INTO weather_alerts (key, active, detail) VALUES (%s, %s, %s) "
            "ON CONFLICT (key) DO UPDATE SET active = EXCLUDED.active, detail = EXCLUDED.detail, updated_at = now()",
            (KEY, active, detail[:500]),
        )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--set", choices=["on", "off"])
    args = ap.parse_args()
    db_url = os.environ.get("DATABASE_URL", DEFAULT_DB_URL)

    if args.set:
        save(args.set == "on", f"수동 설정: {args.set}", db_url)
        print(f"한파특보 상태를 {args.set}(으)로 저장")
        return

    key = read_key()
    if args.probe:
        probe(key)
        return

    try:
        status = fetch_status(key)
    except Exception as e:
        msg = str(e).replace(key, "***")
        sys.exit(f"특보를 받지 못해 DB를 그대로 둡니다: {type(e).__name__}: {msg[:300]}")
    if status is None:
        sys.exit("최근 6일 통보문이 없어 DB를 그대로 둡니다.")
    t6, tm_fc = status
    active = cold_wave_in_seoul_northeast(t6)
    save(active, f"{tm_fc} 발표 기준\n{t6}", db_url)
    print(f"한파특보(서울동북권): {'발효 중' if active else '없음'}  ({tm_fc} 발표 통보문 기준)")
    print(t6)


if __name__ == "__main__":
    main()
