
import { useEffect, useRef, useState } from 'react'
import PlaceCard from './components/PlaceCard.jsx'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL

export default function App() {
  const mapBoxRef = useRef(null)
  const mapRef = useRef(null)
  const markersRef = useRef([])

  const [places, setPlaces] = useState([])
  const [includeOutdoor, setIncludeOutdoor] = useState(false)
  const [mapReady, setMapReady] = useState(false)
  const [error, setError] = useState('')

  // 안암역을 기준 위치로 사용
  const lat = 37.5863
  const lon = 127.0292

  // 현재 월 확인
  const month = new Date().getMonth() + 1
  const isWinter = month >= 11 || month <= 3

  // 실제 API에서 장소 데이터 가져오기
  useEffect(() => {
    async function fetchPlaces() {
      try {
        setError('')

        const params = new URLSearchParams({
          lat: String(lat),
          lon: String(lon),
        })

        // 11~3월이고 야외 포함이 OFF일 때만 실내 필터 + 도보 15분.
        // 야외 포함을 켜면 prefs·walk_min 없이 불러 기본(도보 5분)으로 보여 준다(벤치가 너무 많아지는 걸 막음)
        if (isWinter && !includeOutdoor) {
          params.set('prefs', 'indoor')
          params.set('walk_min', '15')
        }

        const response = await fetch(
          `${API_BASE_URL}/places/nearby?${params.toString()}`
        )

        if (!response.ok) {
          throw new Error(`API 오류: ${response.status}`)
        }

        const result = await response.json()

        setPlaces(result.places ?? result)
      } catch (err) {
        console.error('장소 데이터 불러오기 실패:', err)
        setError('장소 정보를 불러오지 못했습니다.')
      }
    }

    fetchPlaces()
  }, [includeOutdoor, isWinter])

  // 카카오 지도 생성
  useEffect(() => {
    window.kakao.maps.load(() => {
      const { kakao } = window

      const map = new kakao.maps.Map(mapBoxRef.current, {
        center: new kakao.maps.LatLng(lat, lon),
        level: 4,
      })

      mapRef.current = map
      setMapReady(true)
    })
  }, [])

  // 실제 API 장소 데이터로 마커 표시
  useEffect(() => {
    if (!mapReady || !mapRef.current) return

    const { kakao } = window

    // 기존 마커 제거
    markersRef.current.forEach((marker) => marker.setMap(null))
    markersRef.current = []

    // 새로운 장소 마커 생성
    places.forEach((p) => {
      const marker = new kakao.maps.Marker({
        map: mapRef.current,
        position: new kakao.maps.LatLng(p.lat, p.lon),
        title: p.name,
      })

      markersRef.current.push(marker)
    })
  }, [places, mapReady])

  // 카드를 누르면 지도를 해당 장소로 이동
  function moveTo(place) {
    if (!mapRef.current) return

    mapRef.current.panTo(
      new window.kakao.maps.LatLng(place.lat, place.lon)
    )
  }

  return (
    <div>
      <div
        ref={mapBoxRef}
        style={{ width: '100%', height: '50vh' }}
      />

      {/* 야외 포함 토글 */}
      <label>
        <input
          type="checkbox"
          checked={includeOutdoor}
          onChange={(e) => setIncludeOutdoor(e.target.checked)}
        />
        야외 포함
      </label>

      {error && <p>{error}</p>}

      {/* 실제 API 장소 목록 */}
      <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
        {places.map((p) => (
          <li key={p.id}>
            <PlaceCard
              place={p}
              onClick={() => moveTo(p)}
            />
          </li>
        ))}
      </ul>
    </div>
  )
}

