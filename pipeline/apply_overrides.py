"""pipeline/overrides.json의 데스크 조사 결과를 api/data/places.geojson에 반영한다.

여러 번 돌려도 결과가 같다(update는 덮어쓰기, add는 같은 id를 교체).
좌표(lat, lon)가 비어 있는 add 항목은 건너뛰고 알려 준다.

사용:
  python pipeline/apply_overrides.py
  python pipeline/translate_names.py --apply-only   # 추가한 장소에 영어 이름 다시 채우기
  python pipeline/load_places.py      # DB에 반영
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEOJSON = ROOT / "api" / "data" / "places.geojson"
OVERRIDES = Path(__file__).resolve().parent / "overrides.json"

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
PRESETS = {"weekday_9_18": {d: ([["09:00", "18:00"]] if d not in ("sat", "sun") else []) for d in DAYS}}
DEFAULTS = {
    "name_en": None, "address_en": None, "closed_rule": "", "holiday_closed": None, "cold_alert_hours": None, "season": None,
    "amenities": [], "capacity": None, "raw_hours": None, "notes": None,
}


def resolve_hours(v):
    return PRESETS[v] if isinstance(v, str) else v


def main() -> None:
    fc = json.loads(GEOJSON.read_text(encoding="utf-8"))
    ov = json.loads(OVERRIDES.read_text(encoding="utf-8"))
    by_id = {f["properties"]["id"]: f for f in fc["features"]}

    updated = 0
    for pid, patch in ov.get("update", {}).items():
        feat = by_id.get(pid)
        if not feat:
            print(f"  ! 없는 id 건너뜀: {pid}")
            continue
        p = feat["properties"]
        for k, v in patch.items():
            p[k] = resolve_hours(v) if k == "hours" else v
        p["norm_method"] = "desk"
        updated += 1

    added, skipped = 0, []
    for item in ov.get("add", []):
        item = dict(item)
        lat, lon = item.pop("lat"), item.pop("lon")
        if lat is None or lon is None:
            skipped.append(item["id"])
            continue
        props = {**DEFAULTS, **item, "hours": resolve_hours(item.get("hours")), "norm_method": "desk"}
        feat = {"type": "Feature", "id": item["id"], "geometry": {"type": "Point", "coordinates": [lon, lat]}, "properties": props}
        if item["id"] in by_id:
            fc["features"][fc["features"].index(by_id[item["id"]])] = feat
        else:
            fc["features"].append(feat)
        added += 1

    GEOJSON.write_text(json.dumps(fc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"수정 {updated}곳, 추가 {added}곳 → {GEOJSON.relative_to(ROOT)} (전체 {len(fc['features'])}곳)")
    for pid in skipped:
        print(f"  ! 좌표가 없어 추가하지 않음: {pid} (overrides.json에 lat, lon을 넣어 주세요)")


if __name__ == "__main__":
    main()
