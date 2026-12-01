"""도봉구 무료 휴식공간 통합 데이터 생성 스크립트 (파이프라인 v0)

입력(같은 폴더 기준):
  a.csv, b.csv        서울시 공공도서관 / 작은도서관 현황 (cp949)
  shelter.txt         서울시 한파쉼터 API(TbGtnCwP) 1~1000
  shelter2.txt        서울시 한파쉼터 API(TbGtnCwP) 1001~1607
  climate.txt         서울시 기후동행쉼터 API(tbClicomCnt)
  osm.geojson         Overpass Turbo 내보내기 (도봉구 벤치·정자)
출력:
  out/dobong_places.geojson, out/dobong_places.csv, out/issues.csv
"""
import json
import math
import re
import sys
from pathlib import Path

from collections import Counter

import pandas as pd
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).parent))
from normalize_hours import normalize  # noqa: E402

NSTATS = Counter()

SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
OUT = SRC / "out"
OUT.mkdir(exist_ok=True)

GU = sys.argv[2] if len(sys.argv) > 2 else "도봉구"
GUS = GU.split("+")
BBOXES = {"도봉구": (37.62, 37.71, 126.99, 127.07), "중구": (37.54, 37.58, 126.96, 127.03),
          "성북구": (37.57, 37.63, 126.97, 127.08), "동대문구": (37.56, 37.61, 127.02, 127.08), "용산구": (37.51, 37.56, 126.94, 127.02)}
_b = [BBOXES.get(g, (37.4, 37.72, 126.7, 127.2)) for g in GUS]
BBOX = (min(b[0] for b in _b), max(b[1] for b in _b), min(b[2] for b in _b), max(b[3] for b in _b))  # lat_min, lat_max, lon_min, lon_max
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
KDAY = dict(zip("월화수목금토일", DAYS))
WEEKDAYS, WEEKEND = DAYS[:5], DAYS[5:]
# 서울시 겨울철 종합대책 기간(한파쉼터·온열의자 운영 기준)
WINTER = ("2026-11-15", "2027-03-15")

places, issues = [], []


def in_bbox(lat, lon):
    return BBOX[0] <= lat <= BBOX[1] and BBOX[2] <= lon <= BBOX[3]


def times(text):
    return [[a.zfill(5), b.zfill(5)] for a, b in re.findall(r"(\d{1,2}:\d{2})\s*[~?]\s*(\d{1,2}:\d{2})", text)]


def add(p):
    if not in_bbox(p["lat"], p["lon"]):
        issues.append({"id": p["id"], "name": p["name"], "issue": f"좌표가 {GU} 밖 ({p['lat']:.4f}, {p['lon']:.4f})"})
        return
    places.append(p)


def base(pid, name, category, indoor, lat, lon, source, **kw):
    p = dict(id=pid, name=name, category=category, indoor=indoor, lat=round(lat, 7), lon=round(lon, 7),
             address="", access="anyone", hours=None, hours_confidence="unknown", closed_rule="",
             holiday_closed=None, cold_alert_hours=None, season=None, seat_type="", amenities=[],
             capacity=None, source=source, raw_hours="", notes="")
    p.update(kw)
    return p


# ---------- 1. 도서관 ----------
def parse_library_hours(raw, closed):
    raw = str(raw)
    winter = re.search(r"\(동절기[^)]*\)", raw)
    note = winter.group(0) if winter else ""
    s = raw.replace(note, "")
    hours = {d: [] for d in DAYS}
    # '월~토 : 10:00~18:00', '화, 목 : 14:00~17:00', '09:00~18:00'(요일 없음 → 매일) 형식
    if not re.search(r"평일|주말", s):
        spec = r"[월화수목금토일](?:요일)?"
        found = False
        for m in re.finditer(rf"((?:{spec}\s*[~,]\s*)*{spec})\s*:?\s*(\d{{1,2}}:\d{{2}})\s*~\s*(\d{{1,2}}:\d{{2}})", s):
            found = True
            for item in re.split(r"\s*,\s*", m.group(1)):
                ch = re.findall(r"[월화수목금토일]", item.replace("요일", ""))
                if "~" in item and len(ch) == 2:
                    i, j = DAYS.index(KDAY[ch[0]]), DAYS.index(KDAY[ch[1]])
                    for d in DAYS[i:j + 1]:
                        hours[d] = [[m.group(2).zfill(5), m.group(3).zfill(5)]]
                else:
                    for c in ch:
                        hours[KDAY[c]] = [[m.group(2).zfill(5), m.group(3).zfill(5)]]
        if not found and times(s):
            for d in DAYS:
                hours[d] = times(s)
    wk = re.search(r"평일\s*:?(.*?)(?=주말|$)", s)
    if wk:
        for d in WEEKDAYS:
            hours[d] = times(wk.group(1))
    we = re.search(r"주말\s*:?(.*)$", s)
    if we and "휴관" not in we.group(1):
        seg = we.group(1)
        days = ["sat"] if re.search(r"토요일?\s*:", seg) and not re.search(r"일요일?\s*:", seg) else WEEKEND
        for d in days:
            hours[d] = times(seg)
    # 정기 휴관일
    c = str(closed)
    if "만 운영" in c or c == "nan":  # '수요일만 운영'은 휴관 규칙이 아니라 운영 안내
        c = ""
    holiday = "공휴일" in c
    c2 = re.sub(r"(법정\s*)?(임시)?공휴일|휴일", "", c)
    nth = re.search(r"([\d,\s]+)\s*주\s*([월화수목금토일])", c2)
    rule = ""
    if nth:
        rule = f"매월 {nth.group(1).strip()}주 {nth.group(2)}요일"
    else:
        for ch in re.findall(r"([월화수목금토일])(?:요일)?", c2):
            hours[KDAY[ch]] = []
    if not any(hours.values()):
        return None, rule, holiday, note
    return hours, rule, holiday, note


lib = pd.concat([pd.read_csv(SRC / "a.csv", encoding="cp949"), pd.read_csv(SRC / "b.csv", encoding="cp949")])
lib = lib[lib["구명"].isin(GUS)]
for _, r in lib.iterrows():
    name = str(r["도서관명"])
    pid = f"lib-{int(r['도서관 일련번호'])}"
    if "폐관" in name or "휴관중" in str(r["운영시간"]) or "검색 제외" in str(r["운영시간"]):
        issues.append({"id": pid, "name": name, "issue": f"제외: {r['운영시간']}"})
        continue
    hours, rule, holiday, note = parse_library_hours(r["운영시간"], r["정기 휴관일"])
    season = None
    w = re.search(r"동절기\s*(\d{1,2})/(\d{1,2})\s*~\s*(\d{1,2})/(\d{1,2}),\s*(\d{1,2}:\d{2})\s*~\s*(\d{1,2}:\d{2})", note)
    if w:  # 동절기 평일 운영시간을 별도 규칙으로 저장
        season = {"winter_weekday": [w.group(5), w.group(6)],
                  "from": f"{int(w.group(1)):02d}-{int(w.group(2)):02d}", "to": f"{int(w.group(3)):02d}-{int(w.group(4)):02d}"}
    add(base(pid, name, "library", True, r["위도"], r["경도"], "seoul_library", season=season,
             address=r["주소"], hours=hours, hours_confidence="data" if hours else "unknown",
             closed_rule=rule, holiday_closed=holiday, seat_type="열람실",
             raw_hours=f"{r['운영시간']} / 휴관: {r['정기 휴관일']}", notes=note,
             access="anyone" if r["도서관 구분명"] == "공공도서관" else "check"))

# ---------- 2. 한파쉼터 ----------
rows = []
for f in ["shelter.txt", "shelter2.txt"]:
    rows += json.load(open(SRC / f, encoding="utf-8"))["TbGtnCwP"]["row"]
sh = pd.DataFrame(rows).drop_duplicates("SNO")
sh["gu"] = sh.ROAD_NM_ADDR.str.extract(r"서울특별시\s+(\S+구)", expand=False)
sh = sh[(sh.gu.isin(GUS)) & (sh.USE_TYPE == "누구나") & (sh.USE_YN == "Y")]
for _, r in sh.iterrows():
    rm = (r.RMRK or "").strip()
    pid = f"cold-{int(r.SNO)}"
    name = r.RESTAREA_NM
    is_stop = "정류" in name or "(ID:" in name or "정자" in str(r.FACILITY_TYPE2)
    if is_stop:
        stop_id = re.search(r"ID:(\d+)", name)
        amen = []
        if "온열의자" in rm:
            amen.append("heated_seat")
        if "방풍텐트" in rm:
            amen.append("wind_tent")
        add(base(pid, re.sub(r"\s*\(ID:\d+\)", "", name).replace("정류쇼", "정류소"), "bus_stop", False,
                 r.LAT, r.LOT, "seoul_cold_shelter", address=r.ROAD_NM_ADDR,
                 hours={d: [["00:00", "24:00"]] for d in DAYS}, hours_confidence="always",
                 season={"heated_seat": "05:00~24:00", "period": WINTER} if amen else None,
                 seat_type="정류장 좌석", amenities=amen, capacity=r.UTZTN_PSBLTY_NOPE,
                 raw_hours=rm, notes=f"정류소 ID {stop_id.group(1)}" if stop_id else ""))
        continue
    n = normalize(name, rm, NSTATS)
    notes = " / ".join(x for x in [n["note"], n["alert_note"] and f"특보: {n['alert_note']}",
                                   "운영시간 현장·전화 확인 필요" if not n["hours"] else ""] if x)
    add(base(pid, name, "public_office" if "공공청사" in str(r.FACILITY_TYPE2) else "welfare", True,
             r.LAT, r.LOT, "seoul_cold_shelter", address=r.ROAD_NM_ADDR, hours=n["hours"],
             hours_confidence=n["confidence"], holiday_closed=n["holiday_closed"], closed_rule=n["closed_rule"],
             cold_alert_hours=n["alert_hours"], season={"period": WINTER}, seat_type="민원실·로비",
             capacity=r.UTZTN_PSBLTY_NOPE, raw_hours=rm, notes=notes, norm_method=n["method"]))

# ---------- 3. 기후동행쉼터 ----------
to_wgs = Transformer.from_crs("EPSG:5186", "EPSG:4326", always_xy=True)
cl = pd.DataFrame(json.load(open(SRC / "climate.txt", encoding="utf-8"))["tbClicomCnt"]["row"])
cl = cl[cl.GU_NM.isin(GUS)]
cl["lon"], cl["lat"] = to_wgs.transform(cl.MAP_COORD_X.values, cl.MAP_COORD_Y.values)
for _, r in cl.iterrows():
    hr = r.OPER_HR
    t = times(hr)
    if "24시간" in hr:
        hours, conf = {d: [["00:00", "24:00"]] for d in DAYS}, "data"
    elif hr.startswith("평일"):
        hours, conf = {d: (t if d in WEEKDAYS else []) for d in DAYS}, "data"
    else:
        hours, conf = {d: t for d in DAYS}, "weekend_unverified"
    nm = r.CNT_NM if r.CNT_GB != "신한은행" else f"신한은행 {r.CNT_NM}"
    add(base(f"clim-{int(r.SN)}", nm.strip(), "climate_shelter", True, r.lat, r.lon, "seoul_climate_shelter",
             address=r.ROAD_NM_ADDR, hours=hours, hours_confidence=conf,
             holiday_closed=True if r.CNT_GB == "신한은행" else None, seat_type="매장·객장 좌석",
             raw_hours=hr, notes=f"{r.CNT_GB}" + (" · 주말 운영 여부 확인 필요" if conf == "weekend_unverified" else "")))

# ---------- 4. OSM 벤치·정자 ----------
OSM_FILES = {"도봉구": "osm.geojson", "성북구+동대문구": "osm_sb_ddm.geojson", "용산구": "osm_ys.geojson"}
osm = json.load(open(SRC / OSM_FILES[GU], encoding="utf-8"))["features"] if GU in OSM_FILES else []
for ft in osm:
    pr = ft["properties"]
    if pr.get("shelter_type") == "basic_hut" or pr.get("name") == "산악구조대":
        continue
    lon, lat = ft["geometry"]["coordinates"]
    kind = pr.get("leisure") or pr.get("amenity")
    cat = {"bench": "bench", "picnic_table": "picnic_table", "shelter": "gazebo"}[kind]
    amen = ["backrest"] if pr.get("backrest") == "yes" else []
    trail = GU == "도봉구" and lat > 37.676 and lon < 127.036
    add(base(f"osm-{ft['id'].replace('/', '-')}", pr.get("name") or {"bench": "벤치", "picnic_table": "피크닉 테이블", "gazebo": "정자"}[cat],
             cat, False, lat, lon, "openstreetmap", hours={d: [["00:00", "24:00"]] for d in DAYS},
             hours_confidence="always", seat_type="벤치", amenities=amen,
             capacity=int(pr["seats"]) if pr.get("seats") else None,
             notes=("도봉산 등산로 · " if trail else "") + ("등받이 없음" if pr.get("backrest") == "no" else "")))

# ---------- 5. 도봉구 도시공원 (API 6곳 중 5곳, 2018-05-15 기준) ----------
parks = [
    ("11320-00003", "월천근린공원", 37.6474667, 127.0508766, "화장실, 음수대"),
    ("11320-00005", "발바닥공원", 37.6595413, 127.0319617, ""),
    ("11320-00006", "방학사계광장", 37.6624248, 127.0419288, ""),
    ("11320-00002", "초안산 근린공원", 37.6475899, 127.0407593, "주차장, 매점, 화장실, 음수대"),
    ("11320-00001", "둘리(쌍문)근린공원", 37.6533662, 127.029022, "화장실, 음수대, 샘터"),
]
for no, nm, lat, lon, fac in (parks if GU == "도봉구" else []):
    amen = [a for k, a in [("화장실", "toilet"), ("음수대", "water")] if k in fac]
    add(base(f"park-{no}", nm, "park", False, lat, lon, "dobong_city_park",
             hours={d: [["00:00", "24:00"]] for d in DAYS}, hours_confidence="always", amenities=amen,
             seat_type="공원 내 좌석(위치 미상)", raw_hours=fac,
             notes="좌표는 공원 대표점 1개 · 데이터 기준일 2018-05-15"))

# ---------- 중복 정리 ----------
def dist(a, b):
    return math.hypot((a["lat"] - b["lat"]) * 111000, (a["lon"] - b["lon"]) * 88000)

# 한파쉼터로도 지정된 도서관은 도서관 항목 하나로 합친다(운영시간은 도서관 데이터 우선)
def _core(name):
    return re.sub(r"\s|\(.*?\)|서울특별시교육청|" + "|".join(GUS) + r"|구립|성북|동대문|도봉", "", name)

libs = [p for p in places if p["category"] == "library"]
merged = []
for p in places:
    if p["source"] == "seoul_cold_shelter" and "도서관" in p["name"]:
        q = next((l for l in libs if dist(p, l) < 300 and (_core(p["name"]) in _core(l["name"]) or _core(l["name"]) in _core(p["name"]))), None)
        if q:
            q["notes"] = (q["notes"] + " / 한파쉼터 지정").strip(" /")
            q["cold_alert_hours"] = p["cold_alert_hours"]
            issues.append({"id": p["id"], "name": p["name"], "issue": f"도서관 데이터와 합침 → {q['id']} {q['name']}"})
            continue
    merged.append(p)
places = merged

keep = []
# 같은 건물이면 일반 시설을 남기고 '응급대피소' 항목은 특보 정보만 넘겨준 뒤 제외
places.sort(key=lambda p: "응급대피소" in p["name"])
for p in places:
    dup = next((q for q in keep if q["category"] == p["category"] and dist(p, q) < 30
                and p["category"] not in ("bench", "picnic_table", "bus_stop")), None)
    if dup:
        if p["cold_alert_hours"] and "응급대피소" in p["name"]:
            dup["notes"] = (dup["notes"] + " / 한파특보 시 2층 응급대피소 24시간 운영").strip(" /")
        issues.append({"id": p["id"], "name": p["name"], "issue": f"중복으로 제외 → {dup['id']} {dup['name']}"})
        continue
    keep.append(p)
places = keep

# ---------- 저장 ----------
fc = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "id": p["id"], "geometry": {"type": "Point", "coordinates": [p["lon"], p["lat"]]},
     "properties": {k: v for k, v in p.items() if k not in ("lat", "lon")}} for p in places]}
json.dump(fc, open(OUT / f"places_{GU}.geojson", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

flat = pd.DataFrame([{**p, "hours": json.dumps(p["hours"], ensure_ascii=False) if p["hours"] else "",
                      "cold_alert_hours": json.dumps(p["cold_alert_hours"], ensure_ascii=False) if p["cold_alert_hours"] else "",
                      "season": json.dumps(p["season"], ensure_ascii=False) if p["season"] else "",
                      "amenities": ",".join(p["amenities"])} for p in places])
flat.to_csv(OUT / f"places_{GU}.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(issues).to_csv(OUT / f"issues_{GU}.csv", index=False, encoding="utf-8-sig")
print(f"places={len(places)} issues={len(issues)}")
print(flat.groupby(["source", "category"]).size().to_string())
print("normalize:", dict(NSTATS))
