// 온보딩·설정 값(언어, 선호 조건, 기준 위치)을 이 기기에 저장한다.
// 로그인하면 언어·선호 조건은 서버(PATCH /v1/me)에도 맞춰 저장할 예정.
const SETTINGS_KEY = 'userSettings'

export const DEFAULT_SETTINGS = { lang: 'ko', prefs: [], location: { mode: 'current' } }

export function readSettings() {
  try {
    return JSON.parse(localStorage.getItem(SETTINGS_KEY)) || null
  } catch {
    return null
  }
}

export function writeSettings(newSettings) {
  const normalized = {
    lang: newSettings.lang,
    prefs: newSettings.prefs || [],
    location: newSettings.location || { mode: 'current' },
  }
  localStorage.setItem(SETTINGS_KEY, JSON.stringify(normalized))
  return normalized
}
