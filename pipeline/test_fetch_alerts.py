from fetch_alerts import cold_wave_in_seoul_northeast as cold


def test_whole_seoul():
    assert cold("o 한파주의보 : 서울, 인천, 경기도(가평, 양평)")


def test_northeast_in_parentheses():
    assert cold("o 한파경보 : 서울(동북권, 서북권), 경기도(포천)")
    assert not cold("o 한파경보 : 서울(동남권, 서남권), 경기도(포천)")


def test_subzone_written_together():
    assert cold("o 한파주의보 : 서울동북권, 서울서북권")
    assert not cold("o 한파주의보 : 서울동남권, 인천")


def test_other_alerts_ignored():
    assert not cold("o 건조주의보 : 서울, 경기도\no 강풍주의보 : 강원도")
    assert cold("o 건조주의보 : 강원도\no 한파주의보 : 서울")


def test_empty():
    assert not cold("")
    assert not cold("o 특보 없음")


# ── getWthrWrnMsg 응답 해석 ──
from fetch_alerts import latest_status  # noqa: E402

REAL_T6 = "o 풍랑주의보 : 서해중부북쪽안쪽먼바다, 서해중부북쪽바깥먼바다\r\no 한파주의보 : 경기도(안산, 성남, 안양, 군포, 의왕)"


def body(item, code="00"):
    return {"response": {"header": {"resultCode": code}, "body": {"items": {"item": item} if item is not None else ""}}}


def test_real_sample_is_not_seoul():
    # 2026-11-29 실제 응답: 한파주의보가 경기도 일부에만 → 서울동북권 아님
    assert not cold(REAL_T6)


def test_latest_message_wins():
    items = [
        {"tmFc": 202611290300, "tmSeq": 24, "t6": "o 한파주의보 : 서울"},
        {"tmFc": 202611301000, "tmSeq": 25, "t6": REAL_T6},
    ]
    assert latest_status(body(items)) == (REAL_T6, 202611301000)
    assert latest_status(body(items[0])) == ("o 한파주의보 : 서울", 202611290300)


def test_no_messages():
    assert latest_status(body(None)) is None
    assert latest_status(body(None, code="03")) is None
