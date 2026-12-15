// 저장한 장소 (서버: GET /v1/me/saved, PUT·DELETE /v1/me/saved/{id}).
// 상세 화면의 저장 버튼이 "이미 저장했는지" 알 수 있게 저장한 id를 기억해 둔다.
import { api } from './api.js'

let ids = null // Set | null(아직 모름)

export async function fetchSaved({ lat, lon } = {}) {
  const params = new URLSearchParams()
  if (Number.isFinite(lat) && Number.isFinite(lon)) {
    params.set('lat', String(lat))
    params.set('lon', String(lon))
  }
  const query = params.toString()
  const { places } = await api(`/me/saved${query ? `?${query}` : ''}`, { auth: true })
  ids = new Set(places.map((p) => p.id))
  return places
}

export async function isSaved(placeId) {
  if (!ids) await fetchSaved()
  return ids.has(placeId)
}

export async function setSaved(placeId, on) {
  await api(`/me/saved/${encodeURIComponent(placeId)}`, { method: on ? 'PUT' : 'DELETE', auth: true })
  if (ids) {
    if (on) ids.add(placeId)
    else ids.delete(placeId)
  }
}

// 로그아웃·탈퇴 때 다른 계정의 기록이 남지 않게 비운다
export function clearSavedCache() {
  ids = null
}

// ---------- 추천 장소 탭 ----------
// 서버에 추천 기록이 없어서, 가장 최근에 받은 AI 추천 결과를 이 기기에 저장해 보여 준다.
// 추천 결과 화면에서 결과를 받으면 rememberRecommended(situation, places)를 불러 주세요.
const RECOMMENDED_KEY = 'recentRecommended'

export function rememberRecommended(situation, places) {
  try {
    localStorage.setItem(RECOMMENDED_KEY, JSON.stringify({ situation, at: Date.now(), places }))
  } catch {
    // 저장 공간이 없어도 앱은 계속 동작
  }
}

export function recentRecommended() {
  try {
    return JSON.parse(localStorage.getItem(RECOMMENDED_KEY)) || null
  } catch {
    return null
  }
}

export function clearRecommended() {
  localStorage.removeItem(RECOMMENDED_KEY)
}
