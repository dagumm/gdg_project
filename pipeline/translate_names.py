"""F-08 영어 장소명. api/data/places.geojson의 name_en을 채운다.

1) 벤치·피크닉 테이블·정자 같은 일반 이름은 규칙으로 바꾼다(LLM 안 씀).
2) 나머지 고유 이름은 LLM 게이트웨이(F-10)로 25개씩 번역한다.
3) 결과는 pipeline/name_en.json(한국어 → 영어)에 모아 둔다. 사람이 열어서 고칠 수 있고,
   이미 있는 이름은 다시 부르지 않는다.

사용(OpenAI 키가 필요해서 api 컨테이너 안에서 돌린다):
  docker compose run --rm -v ${PWD}:/repo -w /repo api python pipeline/translate_names.py
  python pipeline/translate_names.py --apply-only    # name_en.json을 고친 뒤 다시 반영만
  python pipeline/load_places.py                      # DB에 반영
"""
import argparse
import json
import logging
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "api"))

GEOJSON = ROOT / "api" / "data" / "places.geojson"
MAPPING = Path(__file__).with_name("name_en.json")
GENERIC = {"벤치": "Bench", "피크닉 테이블": "Picnic table", "정자": "Gazebo"}
BATCH = 25
ALLOWED = re.compile(r"^[A-Za-z0-9 .,'&()/\-]+$")


def valid(en: str) -> bool:
    return bool(en) and len(en) <= 80 and bool(ALLOWED.match(en))


def todo_names(fc: dict, mapping: dict) -> list[str]:
    names = {f["properties"]["name"] for f in fc["features"]}
    return sorted(n for n in names if n not in GENERIC and n not in mapping)


def translate(names: list[str], gateway, unavailable=Exception) -> dict[str, str]:
    """25개씩 번역한다. 입력에 없던 이름이나 규칙에 안 맞는 번역은 버린다."""
    out: dict[str, str] = {}
    for i in range(0, len(names), BATCH):
        batch = names[i:i + BATCH]
        try:
            res = gateway.run("translate_names", {"names": batch})
        except unavailable as e:
            print(f"  ! LLM 실패, 여기서 멈춤: {e}")
            break
        for item in res.items:
            en = item.en.strip()
            if item.ko in batch and valid(en):
                out[item.ko] = en
        print(f"  {min(i + BATCH, len(names))}/{len(names)}")
    return out


def apply(fc: dict, mapping: dict) -> int:
    """모든 장소의 name_en을 채운다. 채운 개수를 돌려준다."""
    filled = 0
    for f in fc["features"]:
        p = f["properties"]
        en = GENERIC.get(p["name"]) or mapping.get(p["name"])
        p["name_en"] = en
        filled += en is not None
    return filled


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply-only", action="store_true", help="LLM 없이 name_en.json만 반영")
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="  ! %(message)s")

    fc = json.loads(GEOJSON.read_text(encoding="utf-8"))
    mapping = json.loads(MAPPING.read_text(encoding="utf-8")) if MAPPING.exists() else {}
    todo = todo_names(fc, mapping)

    if todo and not args.apply_only:
        os.environ.setdefault("LLM_TIMEOUT_SEC", "60")  # 25개 묶음은 5초로는 부족
        from app.llm.gateway import LLMUnavailable, get_gateway

        print(f"번역할 이름 {len(todo)}개")
        mapping.update(translate(todo, get_gateway(), LLMUnavailable))
        MAPPING.write_text(json.dumps(dict(sorted(mapping.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    filled = apply(fc, mapping)
    GEOJSON.write_text(json.dumps(fc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    left = todo_names(fc, mapping)
    print(f"name_en 채움: {filled}/{len(fc['features'])}")
    if left:
        print(f"  ! 아직 없는 이름 {len(left)}개: {', '.join(left[:10])}{' …' if len(left) > 10 else ''}")
    print("검토: pipeline/name_en.json을 열어 이상한 번역을 고친 뒤 --apply-only로 다시 반영")


if __name__ == "__main__":
    main()
