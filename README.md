# Free Seat

[![CI](https://github.com/dagumm/gdg_project/actions/workflows/ci.yml/badge.svg)](https://github.com/dagumm/gdg_project/actions/workflows/ci.yml)

성북·동대문 대학가에서 지금 앉아 쉴 수 있는 무료 공간을 찾아 주는 웹앱입니다. 위치와 상황(빠르게 앉기, 공부, 따뜻한 공간)에 맞는 장소를 이유와 함께 추천합니다.

**서비스** https://freeseat.duckdns.org · 서울여대 GDG 팀 프로젝트 (2026.11–12)

<p>
  <img src="docs/images/home.png" width="300" alt="홈: 내 주변 쉼터">
  <img src="docs/images/recommend.png" width="300" alt="상황별 추천 결과와 이유">
</p>

## 서버 구조

<img src="docs/images/architecture.png" width="620" alt="Azure VM 한 대에서 k3s로 웹앱, API, DB, 모니터링을 운영하는 구조">

| 영역 | 사용 기술 |
|---|---|
| 서버 | Azure VM (2코어·4GB), Ubuntu 24.04, k3s |
| 네트워크 | Traefik Ingress, cert-manager(Let's Encrypt), HTTPS 전환 |
| 애플리케이션 | FastAPI, React + Vite, OpenAI API |
| 데이터 | PostgreSQL + PostGIS, Redis |
| CI | GitHub Actions, GitHub Container Registry |
| 모니터링·시험 | Prometheus, Grafana, k6 |

## 운영에서 확인한 것

| 항목 | 내용 | 근거 |
|---|---|---|
| CI | PR마다 테스트, 쿠버네티스 설정 검사, 이미지 3개 빌드. `main`에서는 이미지 저장소에 업로드 | [ci.yml](.github/workflows/ci.yml) |
| 배포 구성 | API 파드 2개, 상태 검사, 자원 요청·제한, 로컬·서버 설정 분리(Kustomize) | [infra/k8s](infra/k8s) |
| 부하 시험 | 가상 사용자 20→50명, 5,986건 중 실패 0건, p95 10ms. 한계는 초당 약 200건 (클러스터 안에서 측정, 추천은 캐시 사용) | [시험 결과](infra/loadtest/README.md) |
| 모니터링 | 대시보드와 알림 규칙 4종 (AI 응답 지연, 대체 응답 증가, API 오류율, 하루 비용) | [alerts.yml](infra/monitoring/alerts.yml) |
| 백업·복원 | DB와 사진을 매일 백업해 14일 보관. 임시 DB에 두 번 복원해 오류 0건 확인 | [복원 방법](docs/runbook.md) |
| 장애 대응 | 5분 점검표, 알림별 대응, 지난 장애의 원인과 조치 기록 | [장애 대응 문서](docs/runbook.md) |

## 해결한 문제

- **호출 제한을 배포했는데 적용되지 않음:** CI가 이미지를 다 만들기 전에 파드를 재시작해 이전 코드가 실행됐습니다. 빌드 완료를 확인한 뒤 재시작하는 순서로 바꿨습니다.
- **자동 갱신이 로그 없이 계속 실패:** 서버 Secret에 공공데이터 API 키가 비어 있었습니다. CronJob을 수동 Job으로 재현해 원인을 찾고 키를 등록했습니다.
- **DB 백업이 없음:** 장애 대응 문서를 쓰다가 발견했습니다. 백업 CronJob을 추가하고 복원까지 시험했습니다.

## 남은 과제

- 서버가 한 대라 VM이 멈추면 서비스도 멈춥니다. 이중화가 필요합니다.
- 백업이 같은 VM에 있습니다. 외부 저장소로 자동 복사해야 합니다.
- 알림을 화면에서만 볼 수 있습니다. 메신저나 메일로 연결해야 합니다.

## 빠른 실행

```bash
cp .env.example .env
docker compose up --build
pip install -r pipeline/requirements.txt
python pipeline/load_places.py   # 처음 한 번: 장소 데이터 넣기
```

API 문서는 http://localhost:8000/docs 에서 볼 수 있습니다. 전체 실행 방법과 API 설명은 [개발 문서](docs/development.md)에 있습니다.

## 폴더와 담당

| 폴더 | 내용 | 담당 |
|---|---|---|
| `api/` | FastAPI 서버, AI 추천 | [dagumm](https://github.com/dagumm) |
| `pipeline/` | 공공데이터 통합, 운영시간 정리 | [dagumm](https://github.com/dagumm) |
| `db/` | PostgreSQL + PostGIS 스키마 | [dagumm](https://github.com/dagumm) |
| `infra/` | 쿠버네티스, 모니터링, 부하 시험 | [dagumm](https://github.com/dagumm) |
| `web/` | React 화면, 카카오맵 | 공동 |
| `docs/` | [기능 명세](docs/feature-spec.md), [개발 문서](docs/development.md), [장애 대응](docs/runbook.md) | 공동 |

## 데이터 출처

서울 열린데이터광장(공공누리), OpenStreetMap(ODbL). 작은도서관 데이터는 비영리로만 사용한다.
