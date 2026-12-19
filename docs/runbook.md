# 장애 대응 문서 (Free Seat 서버)

서버에 문제가 생겼을 때 순서대로 보는 문서. 명령은 2026-12-18 서버에서 확인했다.
모든 `kubectl`은 서버에서 `sudo`로 실행한다. 아래에서 `K`는 `sudo kubectl -n free-seat`의 줄임이다.

```bash
ssh -i ~/.ssh/free-seat-key.pem azureuser@172.207.56.182
K="sudo kubectl -n free-seat"
```

## 0. 먼저 5분 점검

| 순서 | 확인 | 정상 |
|---|---|---|
| 1 | https://freeseat.duckdns.org 열기 | 홈 화면이 뜬다 |
| 2 | `curl https://freeseat.duckdns.org/healthz` | `{"ok":true}` |
| 3 | `$K exec deploy/api -- python -c "import urllib.request as u;print(u.urlopen('http://localhost:8000/readyz').read().decode())"` | `{"ok":true,"places":444}` (DB 연결·장소 수) |
| 4 | `$K get pods` | api 2개·db·redis·web·grafana·prometheus 모두 `Running`, RESTARTS가 늘지 않음 |
| 5 | `$K logs deploy/api --tail=100` | `ERROR`, `Traceback`이 없음 |
| 6 | Grafana 'Free Seat 서비스 상태' 대시보드 (아래 2번) | "발생 중인 알림" 패널이 비어 있음 |

어디가 문제인지 나눠 보기:
- 2번이 안 되면: 서버·Ingress·인증서 문제 → 3번 "사이트가 안 열림"
- 2번은 되는데 3번이 안 되면: DB 문제 → "DB"
- 다 되는데 화면이 이상하면: web 이미지 또는 프론트엔드 코드 → "새 코드가 반영되지 않음"

## 1. 서버 접속

- SSH(22번)는 **방화벽(NSG)에서 내 IP만** 열어 두었다. 집·학교처럼 IP가 바뀌면 접속이 안 된다.
  → Azure 포털 > VM > 네트워킹 > 인바운드 규칙에서 SSH 원본 IP를 지금 IP로 바꾼다.
- **학교 와이파이는 22번을 막는다.** 휴대폰 핫스팟으로 바꾸거나,
  Azure 포털 > VM > 작업 > **실행 명령(Run Command)** > RunShellScript에서 같은 명령을 실행한다.
  (실행 명령은 root로 돌아서 `sudo`가 필요 없다. 결과는 화면 아래에 나온다.)

## 2. 모니터링 보기 (밖으로 열지 않음)

```bash
# 내 PC에서: SSH 터널을 연 채로 둔다
ssh -i ~/.ssh/free-seat-key.pem -L 3000:localhost:3000 -L 9090:localhost:9090 azureuser@172.207.56.182
# 서버에서 (터널 창 안에서)
sudo kubectl -n free-seat port-forward svc/grafana 3000:3000 & sudo kubectl -n free-seat port-forward svc/prometheus 9090:9090
```

- Grafana: http://localhost:3000 (비밀번호는 서버 `grafana.env`)
- 지금 울리는 알림: http://localhost:9090/alerts

> **알림이 어디로도 보내지지 않는다.** Alertmanager·메신저 연결이 없어서 Grafana·Prometheus 화면을 열어야만 보인다. (아래 "알려진 빈틈")

## 3. 알림별 대응 (`infra/monitoring/alerts.yml`)

### LLMSlow — LLM 응답 p95가 3초를 2분 넘게 넘음
- **사용자 영향**: 추천이 느리다. 5초(`LLM_TIMEOUT_SEC`)를 넘으면 그 요청은 이유 없이 결과만 나간다(fallback).
- **확인**: 대시보드 "LLM 응답 시간(p95)"에서 `task`(conditions·explain) 중 어느 쪽이 느린지. OpenAI 상태 페이지(status.openai.com).
- **조치**: 대부분 OpenAI 쪽이라 기다린다. 추천 결과 자체는 DB에서 나오므로 서비스는 계속된다. 오래가면 팀에 "추천 이유가 잠시 안 나온다"고 알린다.

### LLMFallbacksHigh — 10분에 폴백 5번 초과
- **사용자 영향**: 추천 이유 문장이 안 나오고, "추천 설명을 불러오지 못해…" 안내가 뜬다. 장소 추천은 된다.
- **확인**: 대시보드 "LLM 폴백 이유" 패널
  - `no_model`: OpenAI 키가 없음 → `secret.env`의 `OPENAI_API_KEY` 확인 (아래 5번)
  - `budget`: 하루 토큰 한도(`LLM_DAILY_TOKEN_BUDGET`, 기본 20만) 도달 → 다음 날 자동으로 풀린다. 이상한 호출이 몰렸는지 로그 확인
  - `all_failed`: OpenAI 오류·시간 초과 → 로그에서 401(키 만료·잔액 없음)인지, 시간 초과인지 본다
- **조치**: 401이면 OpenAI 결제·키를 확인하고 키를 바꾼다(5번).

### APIErrorsHigh — 5xx 비율 5%를 2분 넘게 넘음
- **사용자 영향**: 화면에 "불러오지 못했습니다"가 뜬다. 가장 급하다.
- **확인**: 0번 점검 3~5번. `$K logs deploy/api --tail=200 | grep -B2 -A15 Traceback`
  - DB 연결 오류(`psycopg`, `connection refused`) → "DB"
  - 방금 배포했다면 → 새 코드 문제일 가능성 → "배포 되돌리기"
- **조치**: 원인이 안 보이면 우선 `$K rollout restart deployment/api`. 파드가 하나씩 바뀌어서 서비스는 끊기지 않는다.

### LLMDailyCostHigh — 24시간 추정 비용 $0.30 초과 (월 $10 한도)
- **사용자 영향**: 없음. 비용 경고다.
- **확인**: 대시보드 "오늘 LLM 추정 비용", "API 요청 수". 누가 추천을 반복 호출하는지 로그에서 `POST /v1/recommend`의 IP를 본다.
- **조치**: 추천은 IP당 분당 10회로 막혀 있다. 그래도 계속 늘면 한도를 낮춘다: `$K set env deployment/api RATE_RECOMMEND=5`.
  OpenAI 대시보드에서 실제 사용 금액도 확인한다.

## 4. 증상별 대응

### 사이트가 안 열림
1. `$K get pods`에서 web·api가 `Running`인지. 아니면 `$K describe pod <이름>` 맨 아래 Events를 본다.
2. `sudo kubectl get pods -n kube-system`에서 traefik이 `Running`인지.
3. 인증서: `$K get certificate` → `freeseat-tls`가 `READY True`인지. False면 `$K describe certificate freeseat-tls`.
   Let's Encrypt는 80번으로 확인하므로 NSG에서 80·443이 열려 있어야 한다.
4. DuckDNS 주소가 VM IP를 가리키는지: `nslookup freeseat.duckdns.org` → `172.207.56.182`.
5. VM 자체가 꺼졌으면 Azure 포털에서 시작한다(학생 구독 크레딧이 끝나면 꺼질 수 있다).

### 사용자 여러 명이 429(요청이 너무 많아요)를 받음
- 호출 제한은 **IP 단위**다. 학교 와이파이처럼 여러 명이 같은 공인 IP를 쓰면 함께 막힌다.
- 데모·행사 때는 잠시 올린다: `$K set env deployment/api RATE_DEFAULT=300 RATE_RECOMMEND=30` (끝나면 원래대로 60·10, 또는 `RATE_DEFAULT-`로 지우기)

### 추천이 0곳으로 나옴
- 먼저 **서버 시각(KST)** 을 본다. 밤에는 실내 장소가 닫혀서 0곳이 정상이다. (`date`는 UTC로 나온다. +9시간)
- 같은 위치를 낮 시각으로 다시 물어본다:
  `curl -X POST https://freeseat.duckdns.org/v1/recommend -H 'Content-Type: application/json' -d '{"lat":37.5863,"lon":127.0292,"situation":"study","at":"2026-12-17T14:00"}'`
- 낮인데도 0곳이면 공휴일 데이터(아래 CronJob)와 장소 데이터(`readyz`의 places 수)를 본다.

### 새 코드가 반영되지 않음
- 이미지는 CI가 main에 머지될 때 만든다. **CI가 끝나기 전에 재시작하면 예전 이미지를 다시 받는다.**
- 순서: GitHub Actions에서 main의 `images (api|web)`가 초록인지 확인 → `$K rollout restart deployment/api` (web은 `deployment/web`)
- 확인: `$K get pods -l app=api -o jsonpath='{.items[*].status.containerStatuses[0].imageID}'`의 digest가 바뀌었는지.

### CronJob 실패 (한파특보 `fetch-alerts` 매시 5분, 공휴일 `fetch-holidays` 매일 04:10)
- **영향**: 한파특보가 안 바뀌면 홈의 겨울 안내가 틀리고, 공휴일이 없으면 공휴일 운영시간 판정이 틀린다.
- 실패한 파드는 재시도 한도(`backoffLimit: 2`)에 닿으면 지워져서 **로그가 남지 않는다.** 직접 한 번 돌려서 본다:
  ```bash
  $K create job --from=cronjob/fetch-alerts alerts-check
  $K logs -f job/alerts-check
  $K delete job alerts-check
  ```
- `DATA_GO_KR_KEY가 없습니다` → `secret.env`에 공공데이터포털 **디코딩 키**를 넣고 다시 적용한다(5번).
- 403 `SERVICE_KEY_IS_NOT_REGISTERED` → 키가 틀렸거나 그 API 활용 신청이 안 됐다(공공데이터포털에서 확인).

### DB
- `$K logs db-0 --tail=50`, `$K exec db-0 -- psql -U app -d app -c "select count(*) from places;"`
- 디스크: DB 볼륨은 1Gi로 요청했지만 k3s 기본 저장소(local-path)라 제한이 걸리지 않고 **VM 디스크를 같이 쓴다.**
  그래서 VM 디스크만 보면 된다: `df -h /` (2026-12-18 기준 29G 중 6.4G 사용). 사진(`photos`)·Prometheus도 같은 디스크다.

## 5. Secret(API 키·비밀번호) 바꾸기

```bash
cd ~/gdg_project
nano infra/k8s/overlays/server/secret.env      # 한 줄에 KEY=값, 공백·따옴표 없이
sudo kubectl apply -k infra/k8s/overlays/server
$K rollout status deployment/api
```
- 새 이름의 Secret이 만들어지고 api·db·CronJob이 그걸 쓰도록 바뀐다. **api와 db 파드가 다시 시작된다.**
- `load-places` Job에서 `field is immutable` 오류가 하나 나오는 건 정상이다(이미 끝난 Job).
- 키 값은 채팅·PR·노션에 붙여 넣지 않는다. 확인할 때도 길이만 본다: `grep '^DATA_GO_KR_KEY=' secret.env | cut -d= -f2- | wc -c`

## 6. 배포 되돌리기

> 이미지 태그가 `latest`라서 **`kubectl rollout undo`로는 되돌아가지 않는다.** (같은 `latest`를 다시 받는다)

- **가장 확실한 방법**: GitHub에서 문제 PR을 Revert → CI가 이미지를 다시 만들면 → `rollout restart`.
- **급할 때**: 배포 전 digest로 고정한다. 배포하기 전에 지금 digest를 적어 둔다:
  ```bash
  $K get pods -l app=api -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'   # 배포 전에 적어 두기
  $K set image deployment/api api=ghcr.io/dagumm/gdg_project-api@sha256:<적어 둔 값>
  ```
  나중에 고친 코드를 배포할 때는 `kubectl apply -k infra/k8s/overlays/server`로 `latest`로 돌려 놓는다.

## 7. 백업과 복원

CronJob `backup-db`(`infra/k8s/base/backup.yaml`)가 매일 03:30에 DB(`pg_dump`)와 사진(`photos` 볼륨)을
`backups` 볼륨에 저장하고, 14일 지난 것은 지운다.

```bash
# 백업이 잘 되고 있는지: 마지막 실행이 Complete인지, 파일이 날마다 생기는지
$K get jobs -l batch.kubernetes.io/cronjob=backup-db 2>/dev/null || $K get jobs | grep backup-db
BK=$(sudo kubectl get pv $($K get pvc backups -o jsonpath={.spec.volumeName}) -o jsonpath={.spec.hostPath.path}{.spec.local.path})
sudo ls -lh $BK
# 지금 바로 한 번 백업
$K create job --from=cronjob/backup-db backup-now && $K logs -f job/backup-now; $K delete job backup-now
```

### 백업을 내 PC로 받기 (가끔, 특히 큰 변경 전에)
`backups` 볼륨도 같은 VM 디스크라 **VM이 통째로 사라지면 백업도 같이 사라진다.** 그래서 가끔 PC로 받아 둔다.

```powershell
ssh -i ~/.ssh/free-seat-key.pem azureuser@172.207.56.182 'P=$(sudo kubectl get pv $(sudo kubectl -n free-seat get pvc backups -o jsonpath={.spec.volumeName}) -o jsonpath={.spec.hostPath.path}{.spec.local.path}) && sudo tar -C "$P" -czf ~/free-seat-backups.tgz . && sudo chown azureuser ~/free-seat-backups.tgz'
scp -i ~/.ssh/free-seat-key.pem azureuser@172.207.56.182:free-seat-backups.tgz .
ssh -i ~/.ssh/free-seat-key.pem azureuser@172.207.56.182 'rm ~/free-seat-backups.tgz'
```
- PowerShell에서 `ssh ... > 파일`로 받지 않는다. PowerShell 5.1이 바이너리를 글자로 바꿔 파일이 깨진다. 위처럼 `scp`로 받는다.
- 백업에는 사용자 이메일·비밀번호 해시가 들어 있다. 공유 폴더·깃에 올리지 않는다.

### DB 복원 (실제 DB를 백업 시점으로 되돌림)
> **되돌릴 수 없다.** 백업 이후에 생긴 가입·저장·제안·이벤트는 사라진다. 복원 전에 지금 상태를 먼저 한 번 백업한다.

```bash
$K create job --from=cronjob/backup-db backup-before-restore && $K wait --for=condition=complete job/backup-before-restore --timeout=120s
sudo ls -lt $BK | head                                  # 되돌릴 파일 고르기 (db-날짜-시각.dump)
F=db-20261219-1046.dump                                 # ← 고른 파일
$K scale deployment/api --replicas=0                    # 복원 중에 쓰기가 섞이지 않게 api를 멈춘다 (사이트 잠시 안 됨)
sudo cat $BK/$F | $K exec -i db-0 -- pg_restore -U app -d app --clean --if-exists --no-owner
$K scale deployment/api --replicas=2
$K exec deploy/api -- python -c "import urllib.request as u;print(u.urlopen('http://localhost:8000/readyz').read().decode())"
```
- `--clean --if-exists`: 표를 지우고 백업 내용으로 다시 만든다. 오류가 0개면 정상이다.
- 이 명령은 12/19 임시 DB에서 두 번(빈 DB, 데이터가 있는 DB) 돌려 오류 0개, `places` 444곳으로 확인했다.

### 사진 복원
```bash
P=$(sudo kubectl get pv $($K get pvc photos -o jsonpath={.spec.volumeName}) -o jsonpath={.spec.hostPath.path}{.spec.local.path})
sudo tar -C $P -xzf $BK/photos-20261219-1046.tar.gz     # ← 고른 파일. 같은 이름 파일은 덮어쓴다
```

## 8. 지난 장애 기록

| 날짜 | 증상 | 원인 | 조치 | 배운 것 |
|---|---|---|---|---|
| 12월 초 | 호출 제한을 배포했는데 동작하지 않음 | CI 이미지 빌드가 끝나기 전에 재시작해 예전 이미지를 받음 | 빌드 완료 뒤 다시 재시작 | **빌드 완료 확인 → rollout restart** 순서 |
| 12월 | 서버에 SSH 접속 안 됨 | 학교 와이파이가 22번 차단 | Azure 실행 명령(Run Command)으로 관리 | 1번 "서버 접속" |
| 12/14~12/18 | 한파특보·공휴일 CronJob이 매번 실패, 로그 없음 | 서버 `secret.env`의 `DATA_GO_KR_KEY`가 처음부터 비어 있음 | 키를 넣고 `apply -k`, 두 Job 직접 실행해 Completed 확인 | 실패 파드는 지워지므로 `create job --from=cronjob`으로 재현. CronJob 실패도 알림이 필요 |
| 12/18 | 겨울에 "공부"·"따뜻한 공간" 추천이 거의 0곳 | 추천 API는 도보 5분, 실내 장소는 대부분 그보다 멀다 | 겨울에는 도보 15분 (#51) | 0곳이면 먼저 **시각(밤인지)** 과 반경을 본다 |
| 12/19 | (장애 아님) 장애 대응 문서를 쓰다가 DB 백업이 없는 걸 발견 | 처음 배포 때 백업을 만들지 않음 | `backup-db` CronJob, 임시 DB 복원 테스트 (#54) | 백업은 **복원해 봐야** 백업이다 |

## 9. 알려진 빈틈 (아직 안 한 것)

| 빈틈 | 위험 | 하면 좋은 것 |
|---|---|---|
| 백업이 VM 안에만 있다 | VM이 통째로 사라지면 백업도 사라진다 (7번 "백업을 내 PC로 받기"로 손으로 보완) | VM 밖(Azure Blob 등)으로 자동 복사 |
| 백업 실패 알림이 없다 | 백업이 멈춰도 모른다 | CronJob 실패 알림과 함께(아래 줄) |
| 알림이 어디로도 안 간다 | 화면을 열어야만 장애를 안다 | Grafana 알림 → 디스코드·메일 연결 |
| CronJob 실패 알림이 없다 | 이번처럼 며칠 동안 모른다 | `kube_job_status_failed` 알림(kube-state-metrics 필요) 또는 Job 마지막 성공 시각 지표 |
| 이미지가 `latest` | 되돌리기가 번거롭다(6번) | CI가 커밋 해시 태그도 올리고 overlay에서 고정 |
| VM 1대 | VM이 멈추면 전체가 멈춘다 | 시범 서비스 규모에서는 감수. 부하 한계는 초당 약 200건 (`infra/loadtest/README.md`) |
