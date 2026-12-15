// 기준 위치 구하기: 설정에서 고른 곳 → 현재 위치 → 안 되면 안암역.
// 저장 화면처럼 홈 밖에서 도보 시간을 계산할 때 쓴다.
export const DEFAULT_LOCATION = { lat: 37.5863, lon: 127.0292 }

export function baseLocation(settings) {
  const saved = settings?.location
  if (saved?.mode === 'manual' && Number.isFinite(saved.lat) && Number.isFinite(saved.lon)) {
    return Promise.resolve({ lat: saved.lat, lon: saved.lon })
  }
  if (!navigator.geolocation) return Promise.resolve(DEFAULT_LOCATION)

  return new Promise((resolve) => {
    navigator.geolocation.getCurrentPosition(
      (pos) => resolve({ lat: pos.coords.latitude, lon: pos.coords.longitude }),
      () => resolve(DEFAULT_LOCATION),
      { timeout: 5000, maximumAge: 60000 },
    )
  })
}
