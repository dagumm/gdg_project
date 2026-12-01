"""운영시간 정규화: 규칙 → (실패 시) LLM → (정보 없음) 유형별 기본값

반환 형식(dict):
  hours            {"mon": [["09:00","18:00"]], ..., "sun": []} 또는 None
  holiday_closed   True / False / None
  holiday_hours    공휴일 별도 운영시간 [[..]] 또는 None
  closed_rule      "매월 2·4주 월요일" 같은 격주 휴관 규칙
  alert_hours      한파·기상특보 시 운영시간(dict) 또는 None
  alert_note       특보 관련 문장 중 시간으로 못 바꾼 내용
  confidence       data | llm | type_default | unknown
  method           rule | llm | default
  note             사람이 볼 메모
"""
import hashlib
import json
import os
import re
from pathlib import Path

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WEEKDAYS, WEEKEND = DAYS[:5], DAYS[5:]
KDAY = dict(zip("월화수목금토일", DAYS))
CACHE_PATH = Path(os.environ.get("LLM_CACHE", Path(__file__).with_name("llm_cache.json")))

TIME = re.compile(r"(\d{1,2})(?::(\d{2})|\s*시)\s*[~?\-]\s*(?:오후\s*)?(\d{1,2})(?::(\d{2})|\s*시)")
DAYSPEC = [  # 긴 표현을 먼저 검사
    (r"토\s*/\s*일\s*/\s*공휴일", WEEKEND, True),
    (r"일\s*/\s*공휴일", ["sun"], True),
    (r"토\s*/\s*일|토\s*·\s*일|주말", WEEKEND, False),
    (r"평일", WEEKDAYS, False),
    (r"공휴일", [], True),
    (r"토요일|\(토\)|^토\b|토\s*:", ["sat"], False),
    (r"(?<!휴)일요일|\(일\)|^일\b|(?<!휴)일\s*:", ["sun"], False),
]
CLOSED_WORDS = re.compile(r"미운영|휴무|휴관|운영\s*안\s*함")


def _hm(h, m):
    return f"{int(h):02d}:{m or '00'}"


def _times(text):
    return [[_hm(a, b), _hm(c, d)] for a, b, c, d in TIME.findall(text)]


def _closure(line, res):
    """'월요일, 법정공휴일 휴관' / '첫째주, 셋째주 월요일 휴관' 같은 휴무 문장 처리"""
    if "공휴일" in line:
        res["holiday_closed"] = True
    body = re.sub(r"(법정\s*)?(임시)?공휴일|휴일|휴관일?|휴무|미운영", " ", line)
    nth = re.findall(r"(첫째|둘째|셋째|넷째|다섯째|[1-5])\s*(?:째)?\s*주?", body)
    wd = re.findall(r"([월화수목금토일])요일", body) or re.findall(r"(?<![가-힣])([월화수목금토일])(?=\s*[,\s]|$)", body)
    if nth and wd and re.search(r"(째|주)", body):
        num = {"첫째": "1", "둘째": "2", "셋째": "3", "넷째": "4", "다섯째": "5"}
        weeks = "·".join(num.get(n, n) for n in nth)
        res["closed_rule"] = f"매월 {weeks}주 {wd[-1]}요일"
    else:
        for ch in wd:
            res["_closed_days"].add(KDAY[ch])


def parse_rules(text):
    """규칙으로 해석. 해석할 수 없는 신호가 있으면 needs_llm=True를 돌려준다."""
    text = (text or "").strip()
    res = {"hours": None, "holiday_closed": None, "holiday_hours": None, "closed_rule": "",
           "alert_hours": None, "alert_note": "", "_closed_days": set(), "needs_llm": False}
    if not text:
        return res

    # 1) 특보 문장은 따로 뽑아낸다
    alert = [m.group(1) for m in re.finditer(r"(?:^|,)\s*([^,\n]*특보[^\n]*)", text, re.M)]
    for a in alert:
        if "24시간" in a:
            res["alert_hours"] = {d: [["00:00", "24:00"]] for d in DAYS}
        else:
            m = re.search(r"(\d{1,2})(?::\d{2}|\s*시)\s*까지", a)
            res["alert_note"] = a.strip() if not m else res["alert_note"]
            if m:
                res["_alert_until"] = f"{int(m.group(1)):02d}:00"
    base = text
    for a in alert:
        base = base.replace(a, " ")

    # 2) 규칙으로 다룰 수 없는 표현 → LLM
    if re.search(r"제외|째\s*주[^\n]*개방|격주|단,", base):
        res["needs_llm"] = True

    # 3) 줄 단위로 요일별 시간 / 휴무 처리
    hours = {}
    lines = [l.strip(" .[]") for l in re.split(r"\n", base) if l.strip()]
    closure_mode = False
    for raw in lines:
        line = re.sub(r"^\s*\d\.\s*", "", raw)
        line = re.sub(r"^(평상시|평시)\s*", "", line).strip()
        if line in ("평시", "평상시", "휴무", ""):
            closure_mode = line == "휴무"
            continue
        t = _times(line)
        spec = None
        for pat, days, hol in DAYSPEC:
            if re.search(pat, line):
                spec = (days, hol)
                break
        if t and spec:
            days, hol = spec
            for d in days:
                hours[d] = t
            if hol and not days:
                res["holiday_hours"] = t
            elif hol:
                res["holiday_hours"] = t
        elif spec and CLOSED_WORDS.search(line) and not t:
            days, hol = spec
            for d in days:
                hours[d] = []
            if hol:
                res["holiday_closed"] = True
            if not days or re.search(r"[월화수목금]요일", line):
                _closure(line, res)
        elif CLOSED_WORDS.search(line) or closure_mode:
            _closure(line, res)
        elif t and not spec:  # '09:00~18:00 개방'처럼 요일이 없으면 판단 보류
            res["needs_llm"] = True

    if hours:
        for d in DAYS:
            hours.setdefault(d, [])
        for d in res["_closed_days"]:
            hours[d] = []
        res["hours"] = hours
    if res.get("_alert_until") and res["hours"]:
        res["alert_hours"] = {d: ([[res["hours"][d][0][0], res["_alert_until"]]] if res["hours"][d] else [])
                              for d in DAYS}
    if res["holiday_hours"] and res["holiday_closed"] is None:
        res["holiday_closed"] = False
    if res["needs_llm"]:
        res["hours"], res["closed_rule"] = None, ""
    # 시간 정보는 없는데 문장이 남아 있으면(주소 안내 등) LLM에게 분류를 맡긴다
    leftover = re.sub(r"(법정\s*)?공휴일|미운영|운영\s*안\s*함|휴관일?|휴무|매주|[월화수목금토일]요일|(?<![가-힣])[월화수목금토일](?![가-힣])|[,\s]", "", base)
    if not res["hours"] and leftover and not res["needs_llm"] and not res["_closed_days"]:
        res["needs_llm"] = True
    return res


# ---------------- LLM 단계 ----------------
LLM_PROMPT = """너는 공공시설 운영시간 문장을 구조화하는 도구다.
아래 '비고' 문장에서 평상시 요일별 운영시간, 공휴일 운영 여부, 격주 휴관 규칙, 특보 시 운영을 뽑아 JSON으로만 답하라.
문장에 없는 시간은 절대 추측하지 말고 null로 둔다. 운영시간과 관계없는 문장(주소, 건물 안내)이면 has_hours_info=false.
시설명: {name}
비고: {text}"""

LLM_SCHEMA = {
    "type": "object",
    "properties": {
        "has_hours_info": {"type": "boolean"},
        "hours": {"type": "object", "nullable": True, "properties": {d: {"type": "array", "items": {"type": "array", "items": {"type": "string"}}} for d in DAYS}},
        "holiday_closed": {"type": "boolean", "nullable": True},
        "holiday_exception": {"type": "string", "nullable": True},
        "closed_rule": {"type": "string", "nullable": True},
        "special_open_rule": {"type": "string", "nullable": True},
        "note": {"type": "string"},
    },
    "required": ["has_hours_info", "note"],
}


def _key(text):
    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()[:16]


def _call_gemini(name, text):
    """GEMINI_API_KEY가 있을 때만 호출. 결과는 캐시에 저장해서 같은 문장은 다시 부르지 않는다."""
    import requests  # 파이프라인 환경에서만 필요

    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"contents": [{"parts": [{"text": LLM_PROMPT.format(name=name, text=text)}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseSchema": LLM_SCHEMA, "temperature": 0}}
    r = requests.post(url, params={"key": os.environ["GEMINI_API_KEY"]}, json=body, timeout=30)
    r.raise_for_status()
    return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])


def _valid(out):
    if not isinstance(out, dict) or "has_hours_info" not in out:
        return False
    for d, iv in (out.get("hours") or {}).items():
        if d not in DAYS or any(not re.fullmatch(r"\d{2}:\d{2}", x) for pair in iv for x in pair):
            return False
    return True


def llm_normalize(name, text, stats):
    cache = json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}
    k = _key(text)
    if k in cache:
        stats["llm_cache_hit"] += 1
        out = cache[k]["output"]
    elif os.environ.get("GEMINI_API_KEY"):
        stats["llm_call"] += 1
        out = _call_gemini(name, text)
        cache[k] = {"text": text, "output": out, "by": os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")}
        CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        stats["llm_pending"] += 1
        return None
    if not _valid(out):
        stats["llm_invalid"] += 1
        return None
    return out


# ---------------- 유형별 기본값 ----------------
def type_default(name):
    if re.search(r"주민센터|구청$|구청\b|청사", name):
        return {d: ([["09:00", "18:00"]] if d in WEEKDAYS else []) for d in DAYS}, "관공서 평일 근무시간(09~18시) 기준 추정"
    return None, ""


def normalize(name, text, stats):
    r = parse_rules(text)
    out = {"hours": r["hours"], "holiday_closed": r["holiday_closed"], "holiday_hours": r["holiday_hours"],
           "closed_rule": r["closed_rule"], "alert_hours": r["alert_hours"], "alert_note": r["alert_note"],
           "confidence": "data" if r["hours"] else "unknown", "method": "rule", "note": ""}
    if r["needs_llm"]:
        llm = llm_normalize(name, text, stats)
        if llm is None:
            out["note"] = "LLM 해석 대기"
        elif llm["has_hours_info"]:
            if llm.get("hours"):
                out["hours"] = {d: llm["hours"].get(d, []) for d in DAYS}
                out["confidence"] = "llm"
            out["method"] = "llm"
            for k in ("holiday_closed", "closed_rule"):
                if llm.get(k) is not None:
                    out[k] = llm[k]
            extra = [llm.get("holiday_exception"), llm.get("special_open_rule"), llm.get("note")]
            out["note"] = " / ".join(x for x in extra if x)
        else:
            out["method"] = "llm"
            out["note"] = llm.get("note", "")
    if not out["hours"]:
        h, why = type_default(name)
        if h:
            out.update(hours=h, confidence="type_default", note=(out["note"] + " / " + why).strip(" /"))
            if out["holiday_closed"] is None:
                out["holiday_closed"] = True
            if out["method"] == "rule":
                out["method"] = "default"
    stats[out["method"] + ":" + out["confidence"]] += 1
    return out
