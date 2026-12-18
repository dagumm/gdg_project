// k6 부하 테스트: 여러 사용자가 동시에 홈(주변 장소) → 상세 → 상황 추천을 쓰는 흐름.
//
// 서버 클러스터 안에서 api 서비스로 직접 보낸다(README 참고). 밖에서 보내면 IP 하나라
// 분당 60회 제한(429)만 재게 된다. 가상 사용자(VU)마다 X-Forwarded-For에 다른 테스트용 IP
// (198.18.0.0/15, 벤치마크 전용 대역)를 붙여 서로 다른 사람처럼 센다. 밖에서 들어오는 요청은
// Traefik이 실제 IP를 마지막에 붙이므로 이 헤더로 제한을 피할 수 없다.
//
// AI 비용: 추천은 위치 3곳 × 상황 3개로 고정하고 시각(at)도 고정해서, setup에서 9번만 LLM을 부르고
// 나머지는 캐시에서 나온다. 즉 "캐시가 있을 때 서버가 버티는 양"을 잰다.
// 이벤트 기록(/v1/events)은 실제 지표 테이블에 쌓이므로 부르지 않는다.
import http from 'k6/http'
import { check, sleep } from 'k6'

const BASE = __ENV.BASE_URL || 'http://api.free-seat.svc.cluster.local'
const AT = __ENV.AT || '2026-12-17T14:00' // 목요일 낮: 실내 장소가 열려 있는 시각
const PEAK = Number(__ENV.PEAK || 50)

const SPOTS = [
  { name: '안암역', lat: 37.5863, lon: 127.0292 },
  { name: '고려대', lat: 37.5894, lon: 127.0323 },
  { name: '회기역', lat: 37.5894, lon: 127.0577 },
]
const SITUATIONS = ['quick_sit', 'study', 'warm_up']

// MODE=stress: 쉬는 시간 없이 초당 요청 수를 올려 한계를 찾는다(주변 장소 70%·상세 20%·추천 10%).
// p95가 1초를 넘으면 바로 멈춰서 실제 사이트가 오래 느려지지 않게 한다.
const MODE = __ENV.MODE || 'users'
const MAX_RPS = Number(__ENV.MAX_RPS || 300)

const STRESS = {
  scenarios: {
    stress: {
      executor: 'ramping-arrival-rate',
      startRate: 20,
      timeUnit: '1s',
      preAllocatedVUs: 100,
      maxVUs: 400,
      exec: 'stress',
      stages: [
        { duration: '30s', target: Math.round(MAX_RPS / 3) },
        { duration: '30s', target: Math.round(MAX_RPS / 3) },
        { duration: '30s', target: Math.round((MAX_RPS * 2) / 3) },
        { duration: '30s', target: Math.round((MAX_RPS * 2) / 3) },
        { duration: '30s', target: MAX_RPS },
        { duration: '30s', target: MAX_RPS },
      ],
    },
  },
  thresholds: {
    'http_req_failed': ['rate<0.01'],
    'http_req_duration': [{ threshold: 'p(95)<1000', abortOnFail: true, delayAbortEval: '10s' }],
    'http_req_duration{api:nearby}': ['p(95)<500'],
    'http_req_duration{api:detail}': ['p(95)<500'],
    'http_req_duration{api:recommend}': ['p(95)<5000'],
  },
  summaryTrendStats: ['avg', 'med', 'p(90)', 'p(95)', 'max'],
}

const USERS = {
  scenarios: {
    users: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '1m', target: 20 },
        { duration: '2m', target: 20 },
        { duration: '1m', target: PEAK },
        { duration: '2m', target: PEAK },
        { duration: '30s', target: 0 },
      ],
    },
  },
  thresholds: {
    'http_req_failed': ['rate<0.01'],
    'http_req_duration{api:nearby}': ['p(95)<500'],
    'http_req_duration{api:detail}': ['p(95)<500'],
    'http_req_duration{api:recommend}': ['p(95)<5000'], // 기능 명세서: AI 추천 5초 이내
  },
  summaryTrendStats: ['avg', 'med', 'p(90)', 'p(95)', 'max'],
}

export const options = MODE === 'stress' ? STRESS : USERS

function ip(n) {
  return `198.18.${Math.floor(n / 250)}.${(n % 250) + 1}`
}

function headers(n) {
  return { 'Content-Type': 'application/json', 'X-Forwarded-For': ip(n) }
}

const pick = (arr) => arr[Math.floor(Math.random() * arr.length)]

function nearby(spot, n) {
  return http.get(
    `${BASE}/v1/places/nearby?lat=${spot.lat}&lon=${spot.lon}&walk_min=15&at=${AT}`,
    { headers: headers(n), tags: { api: 'nearby' } },
  )
}

function recommend(spot, situation, n) {
  return http.post(
    `${BASE}/v1/recommend`,
    JSON.stringify({ lat: spot.lat, lon: spot.lon, situation, at: AT }),
    { headers: headers(n), tags: { api: 'recommend' } },
  )
}

// 시작 전에 한 번: 상세에 쓸 장소 id를 모으고, 추천 9가지를 미리 불러 캐시를 채운다
export function setup() {
  const ids = []
  let n = 900
  for (const spot of SPOTS) {
    const r = nearby(spot, n++)
    for (const p of (r.json('places') || []).slice(0, 10)) ids.push(p.id)
    for (const s of SITUATIONS) recommend(spot, s, n++)
  }
  return { ids }
}

// 사용자 한 명의 흐름: 홈 → (60%) 장소 하나 열기 → (40%) 상황 버튼. 사이사이 1~3초 쉰다
export default function (data) {
  const n = __VU
  const spot = pick(SPOTS)

  const home = nearby(spot, n)
  check(home, { '주변 장소 200': (r) => r.status === 200 })
  sleep(1 + Math.random() * 2)

  if (data.ids.length && Math.random() < 0.6) {
    const d = http.get(`${BASE}/v1/places/${pick(data.ids)}?at=${AT}`, {
      headers: headers(n),
      tags: { api: 'detail' },
    })
    check(d, { '상세 200': (r) => r.status === 200 })
    sleep(1 + Math.random() * 2)
  }

  if (Math.random() < 0.4) {
    const rec = recommend(spot, pick(SITUATIONS), n)
    check(rec, { '추천 200': (r) => r.status === 200 })
    sleep(1 + Math.random() * 2)
  }
}

// 한계 테스트: 요청 하나씩, 쉬지 않음. IP는 매번 달리해 호출 제한에 걸리지 않게 한다
export function stress(data) {
  const n = Math.floor(Math.random() * 60000) // 분당 1만8천 건을 6만 개 IP에 흩뿌림
  const spot = pick(SPOTS)
  const roll = Math.random()
  let r
  if (roll < 0.7) {
    r = nearby(spot, n)
  } else if (roll < 0.9 && data.ids.length) {
    r = http.get(`${BASE}/v1/places/${pick(data.ids)}?at=${AT}`, { headers: headers(n), tags: { api: 'detail' } })
  } else {
    r = recommend(spot, pick(SITUATIONS), n)
  }
  check(r, { '200': (res) => res.status === 200 })
}
