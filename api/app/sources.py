"""데이터 출처 표시(F-04). collected_at은 팀이 원본을 받은 날이다(원본 갱신일 아님)."""

SOURCES = {
    "seoul_library": {
        "name": "서울시 도서관 현황정보",
        "name_en": "Seoul library open data",
        "url": "https://data.seoul.go.kr/dataList/OA-15480/S/1/datasetView.do",
        "license": "공공누리",
        "collected_at": "2026-11-27",
    },
    "seoul_cold_shelter": {
        "name": "서울시 한파쉼터",
        "name_en": "Seoul cold-weather shelters",
        "url": "https://data.seoul.go.kr",
        "license": "공공누리",
        "collected_at": "2026-11-27",
    },
    "seoul_climate_shelter": {
        "name": "서울시 기후동행쉼터",
        "name_en": "Seoul climate shelters",
        "url": "https://data.seoul.go.kr",
        "license": "공공누리",
        "collected_at": "2026-11-27",
    },
    "ddm_gov": {
        "name": "동대문구청 홈페이지",
        "name_en": "Dongdaemun-gu Office website",
        "url": "https://www.ddm.go.kr",
        "license": "공공누리",
        "collected_at": "2026-12-02",
    },
    "openstreetmap": {
        "name": "OpenStreetMap",
        "name_en": "OpenStreetMap",
        "url": "https://www.openstreetmap.org/copyright",
        "license": "ODbL",
        "collected_at": "2026-11-27",
    },
}


def source_info(source: str | None) -> dict | None:
    if not source:
        return None
    return {"id": source, **SOURCES.get(source, {"name": source})}
