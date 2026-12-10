"""F-08 영어 주소. 행정안전부 도로명주소 '영문주소 API'로 장소 주소를 공식 영문 표기로 바꾼다.

1) 주소에서 '도로명 + 건물번호'만 뽑아(층·건물명·괄호는 뺌) API에 물어본다.
2) 결과는 pipeline/address_en.json(한국어 주소 → 영문 주소)에 모아 둔다. 사람이 열어 고칠 수 있고,
   이미 있는 주소는 다시 부르지 않는다. 못 찾은 주소는 끝에 목록으로 보여 준다.
3) places.geojson의 address_en을 채운다. 층·호수 같은 세부는 한국어 주소(address)에 그대로 남는다.

승인키(JUSO_KEY)는 business.juso.go.kr에서 '영문주소' API로 발급받는다. 해외 IP는 막힐 수 있어 국내 PC에서 돌린다.
사용:
  docker compose run --rm -e JUSO_KEY=승인키 -v ${PWD}:/repo -w /repo api python pipeline/translate_addresses.py
  python pipeline/translate_addresses.py --apply-only    # address_en.json을 고친 뒤 다시 반영만
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEOJSON = ROOT / "api" / "data" / "places.geojson"
MAPPING = Path(__file__).with_name("address_en.json")
API_URL = "https://business.juso.go.kr/addrlink/addrEngApi.do"

# '서울' '서울시' → '서울특별시'
PREFIX = re.compile(r"^서울(?:특별)?시?\s+")
# 도로명(…로, …길, 1다길 등) + 건물번호(예: 91-1). 도로명과 번호가 붙어 있어도 된다(삼선교로16길59)
ROAD = re.compile(r"^(\S+구)\s+([가-힣0-9]+(?:로|길))\s*(\d+(?:-\d+)?)(?![0-9])")
# 도로명이 없으면 지번(…동 647-39)
JIBUN = re.compile(r"^(\S+구)\s+([가-힣0-9]+(?:동|가))\s*(\d+(?:-\d+)?)(?![0-9])")


def keyword(address: str) -> str:
    """API에 넣을 검색어: '서울특별시 성북구 고려대로 91-1' 꼴로 줄인다(층·건물명·괄호 빼기)."""
    a = re.sub(r"\(.*?\)", " ", address).replace(",", " ")
    a = re.sub(r"\s+", " ", a).strip()
    a = PREFIX.sub("", a)
    a = re.sub(r"(로|길) (\d+[가-힣]?길)", r"\1\2", a)  # '사가정로 2길' → '사가정로2길'
    for pat in (ROAD, JIBUN):
        m = pat.match(a)
        if m:
            return f"서울특별시 {m.group(1)} {m.group(2)} {m.group(3)}"
    return f"서울특별시 {a}"


def lookup(addr_keyword: str, key: str, opener=urllib.request.urlopen) -> str | None:
    q = urllib.parse.urlencode({
        "confmKey": key, "currentPage": 1, "countPerPage": 1,
        "keyword": addr_keyword, "resultType": "json",
    })
    with opener(f"{API_URL}?{q}", timeout=10) as r:
        data = json.load(r)
    res = data.get("results", {})
    common = res.get("common", {})
    if common.get("errorCode") != "0":
        raise RuntimeError(f"영문주소 API 오류 {common.get('errorCode')}: {common.get('errorMessage')}")
    juso = res.get("juso") or []
    return juso[0].get("roadAddr") if juso else None


def apply(fc: dict, mapping: dict) -> int:
    """모든 장소의 address_en을 채운다. 채운 개수를 돌려준다."""
    filled = 0
    for f in fc["features"]:
        p = f["properties"]
        en = mapping.get(p.get("address") or "")
        p["address_en"] = en
        filled += bool(en)
    return filled


def save(mapping: dict) -> None:
    MAPPING.write_text(json.dumps(mapping, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply-only", action="store_true", help="API 없이 address_en.json만 반영")
    args = ap.parse_args()

    fc = json.loads(GEOJSON.read_text(encoding="utf-8"))
    mapping = json.loads(MAPPING.read_text(encoding="utf-8")) if MAPPING.exists() else {}

    if not args.apply_only:
        key = os.environ.get("JUSO_KEY")
        if not key:
            sys.exit("JUSO_KEY(영문주소 API 승인키)가 필요해요")
        todo = sorted({f["properties"]["address"] for f in fc["features"]
                       if f["properties"].get("address")} - set(mapping))
        print(f"변환할 주소 {len(todo)}개")
        missed = []
        for i, addr in enumerate(todo, 1):
            en = None
            for attempt in range(3):  # 잠깐 끊겨도 다시 시도
                try:
                    en = lookup(keyword(addr), key)
                    break
                except (OSError, TimeoutError) as e:  # 연결 끊김·시간 초과
                    print(f"  재시도 {attempt + 1}/3: {addr} ({e})")
                    time.sleep(2 * (attempt + 1))
            if en:
                mapping[addr] = en
            else:
                missed.append(addr)
            if i % 10 == 0:  # 중간에 멈춰도 결과가 남게 10개마다 저장
                save(mapping)
                print(f"  {i}/{len(todo)}")
            time.sleep(0.1)  # API에 무리 주지 않게
        save(mapping)
        if missed:
            print(f"못 찾은 주소 {len(missed)}개 (address_en.json에 직접 넣어도 됨):")
            for a in missed:
                print(f"  - {a}  →  검색어: {keyword(a)}")

    filled = apply(fc, mapping)
    GEOJSON.write_text(json.dumps(fc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"address_en 채움: {filled}/{sum(1 for f in fc['features'] if f['properties'].get('address'))} (주소 있는 장소 기준)")


if __name__ == "__main__":
    main()
