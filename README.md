# Free Seat (가칭)

성북·동대문 대학가에서 지금 앉아 쉴 수 있는 무료 공간을 찾아주는 웹앱.

## 폴더

| 폴더 | 담당 | 내용 |
|---|---|---|
| `web/` | 프론트엔드 | React + Vite, 카카오맵 |
| `api/` | 백엔드 | FastAPI |
| `pipeline/` | 백엔드 | 공공데이터 통합·운영시간 정규화 |
| `db/` | 백엔드 | PostgreSQL + PostGIS 스키마 |
| `infra/` | 백엔드 | 쿠버네티스 매니페스트 |
| `mock/` | 공용 | API 응답 예시 JSON |

## 실행

```bash
cp .env.example .env
docker compose up --build

# 처음 한 번, 또는 places.geojson이 바뀌었을 때: 장소 데이터를 DB에 넣는다
pip install -r pipeline/requirements.txt
python pipeline/load_places.py

# 공휴일(특일 정보 API, .env의 DATA_GO_KR_KEY 사용). 매년 한 번, 또는 공휴일이 바뀌면
python pipeline/fetch_holidays.py
```

DB 스키마(`db/init.sql`)는 볼륨이 처음 만들어질 때만 적용된다. 스키마가 바뀌면 `docker compose down -v`로 볼륨을 지우고 다시 올린 뒤 데이터를 넣는다.

- API 문서: http://localhost:8000/docs
- 예시: http://localhost:8000/v1/places/nearby?lat=37.5863&lon=127.0292&at=2026-12-02T14:00

## mock

| 파일 | 상황 |
|---|---|
| `nearby_anam_wed1400.json` | 안암역, 수요일 14시 |
| `nearby_hoegi_wed1400_10min.json` | 회기역, 수요일 14시, 도보 10분 |
| `nearby_empty_hoegi_wed1900.json` | 결과 0건 화면용 |
| `place_detail_example.json` | 장소 상세 |

## 작업 규칙

- 이슈 제목은 기능 ID로 시작한다. 예: `F-02 홈 지도 마커`
- `main`에 직접 올리지 않고, 브랜치 → PR로 합친다.
- API 형식을 바꾸면 기능 명세서를 먼저 고친다.
- API 키는 `.env`에만 둔다.

## 데이터 출처

서울 열린데이터광장(공공누리), OpenStreetMap(ODbL). 작은도서관 데이터는 비영리로만 사용한다.
