# Free Seat (가칭)

[![CI](https://github.com/dagumm/gdg_project/actions/workflows/ci.yml/badge.svg)](https://github.com/dagumm/gdg_project/actions/workflows/ci.yml)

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

# 한파특보(기상특보 API). 3주차에 CronJob으로 1시간마다 돌린다
python pipeline/fetch_alerts.py

# 영어 장소명(F-08, .env의 OPENAI_API_KEY 사용). 장소가 늘었을 때만. 결과는 pipeline/name_en.json에서 고칠 수 있다
docker compose run --rm -v ${PWD}:/repo -w /repo api python pipeline/translate_names.py
```

DB 스키마(`db/init.sql`)는 볼륨이 처음 만들어질 때만 자동으로 적용된다. 테이블이 추가되면 아래 한 줄로 반영한다(`CREATE TABLE IF NOT EXISTS`라 기존 데이터는 그대로다).

```bash
docker compose run --rm -v ${PWD}:/repo -w /repo api python pipeline/load_places.py --init
```

- API 문서: http://localhost:8000/docs
- 예시: http://localhost:8000/v1/places/nearby?lat=37.5863&lon=127.0292&at=2026-12-02T14:00

## API

| 메서드·경로 | 기능 | 설명 |
|---|---|---|
| `GET /v1/places/nearby` | F-02 | `lat`, `lon`, `walk_min`(기본 5), `prefs`(indoor,quiet,backrest,long_stay), `at`(테스트용 시각). 응답에 `cold_alert`(한파특보 발효 여부) 포함 |
| `GET /v1/places/{id}` | F-04 | 장소 상세, 원문 운영시간, `source_info`(출처·수집일), 승인된 `photos`(사진 주소)·`comments`(`{text, nickname, created_at}`, 최근 5개) |
| `POST /v1/recommend` | F-03 | `situation`(quick_sit·study·warm_up) 또는 `text`(200자 이하) 중 하나. 장소 3곳과 `reason`, LLM 실패 시 `fallback: true`, 결과 0건이면 `alternative` |
| `POST /v1/events` | F-09 | 사용자 행동 기록. `{"events": [...]}` 최대 20개. 이름은 기능 명세서 6개만: `app_open`(lang, geo)·`results_shown`(screen, count, ms)·`empty_result`(screen, lat, lon → 250m 격자로만 저장)·`situation_click`(situation, fallback)·`card_open`(place_id, rank)·`navigate_click`(place_id, map_app). 202 `{accepted}`, DB 오류면 503 |
| `POST /v1/auth/signup` | 계정 | `{email, password(8~72자), nickname(1~20자)}` → 201 `{token, user, is_new: true}`. 이미 있는 이메일이면 409 `email_taken` |
| `POST /v1/auth/login` | 계정 | `{email, password}` → `{token, user, is_new: false}`. 틀리면 401 `invalid_credentials` |
| `GET /v1/auth/kakao/url` | 계정 | `redirect_uri`, `state`(앱이 만든 임의 값 8자 이상) → `{url}`. 이 주소로 보내면 카카오 로그인 후 `redirect_uri?code=…&state=…`로 돌아온다 |
| `POST /v1/auth/kakao` | 계정 | `{code, redirect_uri}` → `{token, user, is_new}`. 처음 로그인이면 `is_new: true`(온보딩으로 보내기) |
| `GET·PATCH·DELETE /v1/me` | 계정 | 내 정보 `{id, nickname, email, kakao, lang, prefs}`. PATCH로 `nickname`·`lang`(ko·en)·`prefs`(최대 3개) 변경, DELETE는 탈퇴(저장한 장소도 삭제) |
| `GET /v1/me/saved` | 계정 | 저장한 장소를 홈 카드와 같은 모양으로, 최근 저장 순. `lat`·`lon`을 주면 `walk_min` 계산(없으면 null) |
| `PUT·DELETE /v1/me/saved/{id}` | 계정 | 장소 저장·저장 취소. 204, 없는 장소면 404 `place_not_found` |
| `POST /v1/places/{id}/edits` | 정보 수정 | 로그인 필요, `multipart/form-data`: `hours`·`source`(100자)·`comment`(한 줄 코멘트 100자)·`amenities`(쉼표로: backrest,outlet,wifi,restroom,water,heating)·`photos`(최대 4장, JPEG·PNG·WebP, 장당 8MB) 중 하나 이상 → 201 `{id, status: "pending", photos}`. 바로 반영되지 않고 검토 후 승인된다 |
| `GET /v1/photos/{file}` | 정보 수정 | 승인된 내부 사진(JPEG). 검토 전이면 404 |
| `GET /metrics` | F-10·F-12 | Prometheus 메트릭(LLM 호출·지연·토큰·추정 비용·캐시·폴백) |
| `GET /healthz`, `/readyz` | 운영 | 프로세스 살아 있음 / DB까지 준비됨 |

계정 API는 `Authorization: Bearer <token>` 헤더로 로그인 상태를 보낸다(토큰 유효기간 30일, 로그아웃은 앱에서 토큰을 지우면 된다). 오류는 `detail`에 코드로 준다: `email_taken`, `invalid_credentials`, `unauthorized`(401: 다시 로그인), `kakao_failed`, `kakao_not_configured`, `bad_redirect_uri`, `auth_not_configured`, `place_not_found`. 회원가입·로그인·카카오는 IP당 분당 10회(`RATE_AUTH`)로 제한한다.

서버에 계정을 켜려면 `secret.env`에 `AUTH_SECRET`(`openssl rand -hex 32`)과 `KAKAO_REST_KEY`(카카오 개발자 콘솔 > 앱 키 > REST API 키)를 넣고, 카카오 콘솔 > 카카오 로그인에서 기능을 켜고 Redirect URI에 `https://freeseat.duckdns.org/`와 `http://localhost:5173/`를 등록한다. 동의 항목은 닉네임(`profile_nickname`)만 쓴다. DB에는 `load_places.py --init`으로 `users`·`saved_places` 테이블을 추가한다.

정보 수정 제안은 바로 반영하지 않는다. 사진은 다시 인코딩해 위치정보(EXIF)를 지우고 긴 변 1600px로 줄여 `PHOTO_DIR`(서버는 `photos` 볼륨)에 저장한다. 오류 코드: `empty_edit`, `comment_too_long` 등 `*_too_long`, `unknown_amenities`, `too_many_photos`, `photo_too_large`(413), `unsupported_photo`(415). 검토는 API 파드에서 한다.

```bash
kubectl -n free-seat exec deploy/api -- python -m app.review list        # 대기 목록(사진 경로, overrides.json 참고 줄 포함)
kubectl -n free-seat exec deploy/api -- python -m app.review approve 12  # 사진·코멘트가 상세에 보인다
kubectl -n free-seat exec deploy/api -- python -m app.review reject 13   # 사진 파일도 지운다
```

승인해도 운영시간·편의 요소·출처는 자동으로 바뀌지 않는다. 확인한 뒤 `pipeline/overrides.json`에 옮기고 `apply_overrides.py` → `load_places.py`로 반영한다. 탈퇴하면 그 사람의 수정 제안과 사진 파일도 지운다.

## 모니터링 (F-12)

`docker compose up -d --build`를 하면 Prometheus와 Grafana가 같이 뜬다.

| 주소 | 내용 |
| --- | --- |
| http://localhost:3000 | Grafana (admin / admin). 첫 화면이 'Free Seat 서비스 상태' 대시보드 |
| http://localhost:9090/alerts | Prometheus 알림 규칙과 지금 울리는 알림 |

대시보드(`infra/monitoring/grafana/dashboards/free-seat.json`) 패널: 발생 중인 알림, 오늘 LLM 추정 비용, API 오류율, 오늘 받은 이벤트, API 요청 수·응답 시간(p95), LLM 호출 결과·응답 시간(p95), LLM 폴백 이유, 이벤트 이름별 수.

알림 규칙(`infra/monitoring/alerts.yml`):

| 알림 | 조건 |
| --- | --- |
| LLMSlow | LLM 응답 p95가 3초를 2분 넘게 넘음 |
| LLMFallbacksHigh | 10분에 폴백 5번 초과 |
| APIErrorsHigh | 5xx 비율 5%를 2분 넘게 넘음 |
| LLMDailyCostHigh | 24시간 추정 비용 $0.30 초과 (월 $10 한도) |

대시보드를 Grafana 화면에서 고쳤다면 Share → Export → JSON으로 받아 위 파일을 덮어쓴다.

서버에서 알림이 울리거나 장애가 났을 때: [docs/runbook.md](docs/runbook.md) (서버 접속, 알림별 대응, 증상별 대응, Secret 바꾸기, 배포 되돌리기, 지난 장애 기록)

## 쿠버네티스 (로컬, Docker Desktop)

Docker Desktop 설정에서 Kubernetes를 켠 뒤:

```bash
docker compose down                       # compose와 같이 띄우지 않는다
copy infra\k8s\overlays\local\secret.env.example infra\k8s\overlays\local\secret.env   # 값 채우기
docker build -t free-seat-api:dev ./api
docker build -t free-seat-pipeline:dev -f pipeline/Dockerfile .
kubectl apply -k infra/k8s/overlays/local
kubectl get pods -n free-seat -w          # db·api·redis Running, Job 2개 Completed
```

- 확인: http://localhost:8080/readyz
- 처음 1~2분은 DB가 뜨기 전이라 Job이 `Error`로 보이다가 자동 재시도로 `Completed`가 된다.
- 코드를 바꾼 뒤: 이미지 다시 빌드 → `kubectl rollout restart deployment/api -n free-seat`
- Job 다시 돌리기: `kubectl delete job load-places -n free-seat` → `kubectl apply -k infra/k8s/overlays/local`
- 자동 갱신(CronJob): 한파특보 매시 5분, 공휴일 매일 04:10. 확인 `kubectl get cronjobs -n free-seat`
- CronJob 바로 한 번 돌리기: `kubectl create job --from=cronjob/fetch-alerts alerts-now -n free-seat`
- 전부 지우기: `kubectl delete namespace free-seat`
- 백업(CronJob `backup-db`): 매일 03:30 DB(`pg_dump`)와 사진을 `backups` 볼륨에 저장, 14일 보관. 복원은 `docs/runbook.md`

## mock

| 파일 | 상황 |
|---|---|
| `nearby_anam_wed1400.json` | 안암역, 수요일 14시 |
| `nearby_hoegi_wed1400_10min.json` | 회기역, 수요일 14시, 도보 10분 |
| `nearby_empty_hoegi_wed1900.json` | 결과 0건 화면용 |
| `place_detail_example.json` | 장소 상세 |
| `recommend_warm_up_anam.json` | AI 추천(몸 녹이기) |
| `recommend_fallback.json` | AI 추천 실패 시: 이유 없이 결과만 |
| `recommend_empty.json` | AI 추천 0건: 도보 10분 대안 |

## 작업 규칙

- 이슈 제목은 기능 ID로 시작한다. 예: `F-02 홈 지도 마커`
- `main`에 직접 올리지 않고, 브랜치 → PR로 합친다.
- API 형식을 바꾸면 기능 명세서를 먼저 고친다.
- API 키는 `.env`에만 둔다.

## 데이터 출처

서울 열린데이터광장(공공누리), OpenStreetMap(ODbL). 작은도서관 데이터는 비영리로만 사용한다.
