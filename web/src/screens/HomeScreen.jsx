// 홈 화면 (와이어프레임 Home 1): 로고·서비스명, 인사, 상황 버튼 3개, 겨울 안내 띠 + 야외 장소 보기,
// 기준 위치, 지도, 장소 카드. 카드를 누르면 상세(DetailScreen.jsx).
// 상황 버튼은 onSituation(quick_sit|study|warm_up, lat, lon)으로 알리고, 추천 결과(App.jsx)를 받아 목록에 보여 준다.
import { useEffect, useRef, useState } from 'react'
import PlaceCard from '../components/PlaceCard.jsx'
import DetailScreen from './DetailScreen.jsx'
import { API_BASE_URL } from '../lib/api.js'
import Logo from '../components/Logo.jsx'
import './HomeScreen.css'

const DEFAULT_LAT = 37.5863
const DEFAULT_LON = 127.0292

// 서비스 지역(성북구·동대문구)을 대략 감싸는 사각형
function inServiceArea(lat, lon) {
  return lat >= 37.56 && lat <= 37.63 && lon >= 126.98 && lon <= 127.09
}

// 상황 버튼 (서버 /v1/recommend의 situation 값)
const SITUATIONS = [
  { value: 'quick_sit', ko: '빠르게 앉기', en: 'Quick seat' },
  { value: 'study', ko: '공부', en: 'Study' },
  { value: 'warm_up', ko: '따뜻한 공간', en: 'Warm place' },
]

export default function HomeScreen({
  settings,
  onOpenSettings,
  nickname,
  onSituation,
  recommendedPlaces = [],
  recommendLoading = false,
  recommendError = '',
  currentSituation = null,
}) {
  const mapBoxRef = useRef(null)
  const mapRef = useRef(null)
  const markersRef = useRef([])

  const [places, setPlaces] = useState([])
  const [includeOutdoor, setIncludeOutdoor] = useState(false)
  const [mapReady, setMapReady] = useState(false)
  const [error, setError] = useState('')

  // 브라우저가 알려 준 현재 위치. null이면 아직 모름, 'failed'면 못 받음
  const [geo, setGeo] = useState(() =>
    navigator.geolocation ? null : 'failed'
  )

  // 고른 장소(상세 화면에 넘긴다)
  const [selectedPlace, setSelectedPlace] = useState(null)

  const isEnglish = settings.lang === 'en'

  // 기준 위치 정하기: 설정에서 고른 곳 → 없으면 현재 위치 → 그것도 안 되면 안암역
  const savedLocation = settings.location
  const useManual = savedLocation?.mode === 'manual'

  useEffect(() => {
    if (useManual || !navigator.geolocation) return

    navigator.geolocation.getCurrentPosition(
      (position) =>
        setGeo({
          lat: position.coords.latitude,
          lon: position.coords.longitude,
        }),
      () => setGeo('failed')
    )
  }, [useManual])

  // locationName: null이면 현재 위치, 'default'면 안암역(기본), 그 밖은 고른 장소 이름
  let lat = DEFAULT_LAT
  let lon = DEFAULT_LON
  let locationName = 'default'
  if (useManual) {
    lat = savedLocation.lat
    lon = savedLocation.lon
    locationName = savedLocation.name
  } else if (geo && geo !== 'failed') {
    lat = geo.lat
    lon = geo.lon
    locationName = null
  }

  const locationLabel =
    locationName === null
      ? (isEnglish ? 'Current location' : '현재 위치')
      : locationName === 'default'
        ? (isEnglish ? 'Anam Station (default)' : '안암역 (기본)')
        : locationName

  // 현재 월 확인
  const month = new Date().getMonth() + 1
  const isWinter = month >= 11 || month <= 3

  // 주변 장소 API
  useEffect(() => {
    async function fetchPlaces() {
      try {
        setError('')

        const params = new URLSearchParams({
          lat: String(lat),
          lon: String(lon),
        })

        // 사용자가 선택한 선호 조건
        // '야외 포함'을 켜면 실내 조건은 빼서 야외 장소도 같이 나오게 한다
        const selectedPrefs = includeOutdoor
          ? settings.prefs.filter((p) => p !== 'indoor')
          : [...settings.prefs]

        // 겨울철 실내 선호 기본 적용
        if (
          isWinter &&
          !includeOutdoor &&
          !selectedPrefs.includes('indoor')
        ) {
          selectedPrefs.push('indoor')
        }

        // 선택한 선호 조건을 API에 전달
        if (selectedPrefs.length > 0) {
          params.set('prefs', selectedPrefs.join(','))
        }

        // 겨울에는 실내 장소가 멀리 있어 도보 15분. 야외 포함을 켜도 같은 반경을 유지해 실내 장소가 사라지지 않게 한다
        if (isWinter) {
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
        setError(
          isEnglish
            ? 'Failed to load places.'
            : '장소 정보를 불러오지 못했습니다.'
        )
      }
    }

    fetchPlaces()
  }, [
    includeOutdoor,
    isWinter,
    lat,
    lon,
    settings.prefs,
    isEnglish,
  ])

  // 카카오 지도 생성
  useEffect(() => {
    // 카카오 지도 SDK를 못 불러오면(등록 안 된 주소·네트워크) 지도만 빼고 나머지 화면은 보여 준다
    if (!window.kakao?.maps) {
      console.warn('카카오 지도 SDK를 불러오지 못했어요. 카카오 콘솔의 JavaScript SDK 도메인을 확인하세요.')
      return
    }
    window.kakao.maps.load(() => {
      const { kakao } = window

      const map = new kakao.maps.Map(mapBoxRef.current, {
        center: new kakao.maps.LatLng(DEFAULT_LAT, DEFAULT_LON),
        level: 4,
      })

      mapRef.current = map
      setMapReady(true)
    })
  }, [])

  // 현재 위치로 지도 중심 이동
  useEffect(() => {
    if (!mapReady || !mapRef.current) return

    mapRef.current.setCenter(
      new window.kakao.maps.LatLng(lat, lon)
    )
  }, [lat, lon, mapReady])

  // 장소 마커 표시
  useEffect(() => {
    if (!mapReady || !mapRef.current) return

    const { kakao } = window

    markersRef.current.forEach((marker) => marker.setMap(null))
    markersRef.current = []

    places.forEach((p) => {
      const marker = new kakao.maps.Marker({
        map: mapRef.current,
        position: new kakao.maps.LatLng(p.lat, p.lon),
        title: p.name,
      })

      markersRef.current.push(marker)
    })
  }, [places, mapReady])

  // 카드를 누르면 지도를 그 장소로 옮기고 상세 화면을 연다
  function openDetail(place) {
    if (mapRef.current) {
      mapRef.current.panTo(
        new window.kakao.maps.LatLng(place.lat, place.lon)
      )
    }
    setSelectedPlace(place)
  }

  const visiblePlaces = recommendedPlaces.length > 0 ? recommendedPlaces : places

  return (
    <div className="screen home">
      {/* 로고 · 서비스명 */}
      <header className="home-brand">
        <span className="home-brand-logo"><Logo size={32} /></span>
        <span>Free Seat</span>
      </header>

      {/* 인사 */}
      <h1 className="home-greeting">
        {isEnglish
          ? <>Hi{nickname ? `, ${nickname}` : ''}!<br />What kind of place are you looking for?</>
          : <>{nickname ? `${nickname}님` : '안녕하세요'}<br />지금 어떤 장소를 찾아볼까요?</>}
      </h1>

      {/* 상황 버튼 3개 */}
      <div className="home-situations">
        {SITUATIONS.map((s) => (
          <button key={s.value} type="button" onClick={() => onSituation?.(s.value, lat, lon)}>
            {isEnglish ? s.en : s.ko}
          </button>
        ))}
      </div>

      {/* 겨울 안내 띠 + 야외 장소 보기 */}
      <div className="home-winter">
        <p>
          {isWinter
            ? (isEnglish ? 'In winter, indoor places come first.' : '겨울에는 실내 장소를 먼저 보여드릴게요')
            : (isEnglish ? 'Indoor places come first.' : '실내 장소를 먼저 보여드릴게요')}
          <br />
          {includeOutdoor
            ? (isEnglish ? 'Outdoor benches are shown.' : '야외 벤치도 함께 보여드려요')
            : (isEnglish ? 'Outdoor benches are hidden.' : '야외 벤치 보여주기는 꺼져있어요')}
        </p>
        <label className="home-switch">
          <input
            type="checkbox"
            role="switch"
            checked={includeOutdoor}
            onChange={(e) => setIncludeOutdoor(e.target.checked)}
          />
          <span aria-hidden="true" />
          {isEnglish ? 'Show outdoor' : '야외 장소 보기'}
        </label>
      </div>

      <hr className="home-divider" />

      {/* 기준 위치 */}
      <p className="home-label">
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
          <path d="M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5z" fill="currentColor" />
        </svg>
        {isEnglish ? 'Nearby shelters' : '추천 주변 쉼터'}
      </p>
      <div className="home-location">
        <h2>
          {isEnglish ? `Based on ${locationLabel}` : `${locationLabel} 기준으로 설정했어요`}
        </h2>
        <button type="button" onClick={onOpenSettings}>
          {isEnglish ? 'Change' : '변경'}
        </button>
      </div>

      {!inServiceArea(lat, lon) && (
        <p className="home-note">
          {isEnglish
            ? 'This location is outside our service area (Seongbuk·Dongdaemun). There may be no places nearby.'
            : '이 위치는 서비스 지역(성북·동대문) 밖이에요. 근처에 쉼터가 없을 수 있어요.'}
        </p>
      )}

      {/* 지도 */}
      <div ref={mapBoxRef} className="home-map" />

      {error && <p className="home-note">{error}</p>}

      {/* 추천 결과: 상황 버튼을 누르면 목록을 추천 장소로 바꾼다 */}
      {recommendLoading && (
        <p className="home-note">
          {isEnglish ? 'Finding places for you...' : '상황에 맞는 장소를 찾는 중이에요...'}
        </p>
      )}
      {recommendError && <p className="home-note">{recommendError}</p>}
      {currentSituation && recommendedPlaces.length > 0 && (
        <p className="home-note">{isEnglish ? 'Recommended places' : '추천 장소'}</p>
      )}

      {/* 장소 카드 */}
      <ul className="home-list">
        {visiblePlaces.map((p) => (
          <li key={p.id}>
            <PlaceCard
              place={p}
              onClick={() => openDetail(p)}
              lang={settings.lang}
            />
          </li>
        ))}
      </ul>

      {/* 상세 화면: screens/DetailScreen.jsx */}
      {selectedPlace && (
        <DetailScreen
          place={selectedPlace}
          lang={settings.lang}
          onBack={() => setSelectedPlace(null)}
        />
      )}
    </div>
  )
}
