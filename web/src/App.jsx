
import { useEffect, useRef, useState } from 'react'
import PlaceCard from './components/PlaceCard.jsx'
import Onboarding from './components/Onboarding.jsx'
import { hoursInfo } from './lib/hours.js'

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'https://freeseat.duckdns.org/v1'
).replace(/\/$/, '')

const DEFAULT_LAT = 37.5863
const DEFAULT_LON = 127.0292
const SETTINGS_KEY = 'userSettings'

// 서비스 지역(성북구·동대문구)을 대략 감싸는 사각형
function inServiceArea(lat, lon) {
  return lat >= 37.56 && lat <= 37.63 && lon >= 126.98 && lon <= 127.09
}

// 저장된 설정 불러오기
function readSettings() {
  try {
    return JSON.parse(localStorage.getItem(SETTINGS_KEY)) || null
  } catch {
    return null
  }
}

// 상세 정보에서 필드값 가져오기
function getDetailValue(data, keys) {
  for (const key of keys) {
    if (
      data?.[key] !== undefined &&
      data?.[key] !== null &&
      data[key] !== ''
    ) {
      const value = data[key]

      if (Array.isArray(value)) return value.join(', ')
      if (typeof value === 'object') return JSON.stringify(value)

      return String(value)
    }
  }

  return '정보 없음'
}

// API의 access 값을 이용 대상 문구로 바꾼다
function accessText(access, isEnglish) {
  if (access === 'anyone') return isEnglish ? 'Anyone' : '누구나'
  if (access === 'check') return isEnglish ? 'Check before visiting' : '확인 필요'
  return isEnglish ? 'No information' : '정보 없음'
}

export default function App() {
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

  // 온보딩 및 설정
  const [settings, setSettings] = useState(
    () => readSettings() || { lang: 'ko', prefs: [], location: { mode: 'current' } }
  )
  const [showSettings, setShowSettings] = useState(
    () => !readSettings()
  )

  // 상세 화면 상태
  const [selectedPlace, setSelectedPlace] = useState(null)
  const [detail, setDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')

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

  // 설정 저장
  function saveSettings(newSettings) {
    const normalizedSettings = {
      lang: newSettings.lang,
      prefs: newSettings.prefs || [],
      location: newSettings.location || { mode: 'current' },
    }

    localStorage.setItem(
      SETTINGS_KEY,
      JSON.stringify(normalizedSettings)
    )

    setSettings(normalizedSettings)
    setShowSettings(false)
  }

  // 주변 장소 API
  useEffect(() => {
    // 온보딩 또는 설정 중에는 API 호출하지 않음
    if (showSettings) return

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
    showSettings,
    isEnglish,
  ])

  // 카카오 지도 생성
  useEffect(() => {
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

  // 카드 클릭 시 상세 API 호출
  // 카카오맵 길찾기: 카카오맵(앱 또는 웹)을 열어 이 장소까지 길 안내
  function openKakaoMap(place) {
    const url = `https://map.kakao.com/link/to/${encodeURIComponent(
      place.name
    )},${place.lat},${place.lon}`

    window.open(url, '_blank', 'noopener,noreferrer')
  }

  async function openDetail(place) {
    if (mapRef.current) {
      mapRef.current.panTo(
        new window.kakao.maps.LatLng(place.lat, place.lon)
      )
    }

    setSelectedPlace(place)
    setDetail(null)
    setDetailError('')
    setDetailLoading(true)

    try {
      const response = await fetch(
        `${API_BASE_URL}/places/${encodeURIComponent(place.id)}`
      )

      if (!response.ok) {
        throw new Error(`상세 API 오류: ${response.status}`)
      }

      const result = await response.json()
      setDetail(result.place ?? result)
    } catch (err) {
      console.error('상세 정보 불러오기 실패:', err)
      setDetailError(
        isEnglish
          ? 'Failed to load details.'
          : '상세 정보를 불러오지 못했습니다.'
      )
    } finally {
      setDetailLoading(false)
    }
  }

  // 상세 화면 닫기
  function closeDetail() {
    setSelectedPlace(null)
    setDetail(null)
    setDetailError('')
  }

  const detailData = detail?.place ?? detail

  return (
    <div>
      {/* 지도 */}
      <div
        ref={mapBoxRef}
        style={{ width: '100%', height: '50vh' }}
      />

      {/* 기준 위치 + 설정 버튼 */}
      <div>
        {isEnglish ? 'Location' : '기준 위치'}: {locationLabel}{' '}
        <button onClick={() => setShowSettings(true)}>
          {isEnglish ? 'Change · Settings' : '변경 · 설정'}
        </button>
      </div>

      {!inServiceArea(lat, lon) && (
        <p>
          {isEnglish
            ? 'This location is outside our service area (Seongbuk·Dongdaemun). There may be no places nearby.'
            : '이 위치는 서비스 지역(성북·동대문) 밖이에요. 근처에 쉼터가 없을 수 있어요.'}
        </p>
      )}

      {/* 야외 포함 토글 */}
      <label>
        <input
          type="checkbox"
          checked={includeOutdoor}
          onChange={(e) => setIncludeOutdoor(e.target.checked)}
        />
        {isEnglish ? 'Include outdoor' : '야외 포함'}
      </label>

      {error && <p>{error}</p>}

      {/* 장소 목록 */}
      <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
        {places.map((p) => (
          <li key={p.id}>
            <PlaceCard
              place={p}
              onClick={() => openDetail(p)}
              lang={settings.lang}
            />
          </li>
        ))}
      </ul>

      {/* 상세 화면 */}
      {selectedPlace && (
        <section style={{
          padding: '20px',
          border: '1px solid #ddd',
          marginTop: '20px',
        }}>
          <button onClick={closeDetail}>
            {isEnglish ? 'Back' : '뒤로 가기'}
          </button>

          <h2>{isEnglish ? selectedPlace.name_en || selectedPlace.name : selectedPlace.name}</h2>
          <button onClick={() => openKakaoMap(selectedPlace)}>
            {isEnglish ? 'Directions' : '길찾기'}
          </button>

          {detailLoading && (
            <p>
              {isEnglish
                ? 'Loading details...'
                : '상세 정보를 불러오는 중...'}
            </p>
          )}

          {detailError && <p>{detailError}</p>}

          {detailData && !detailLoading && (
            <div>
              <p>
                <strong>{isEnglish ? 'Operating Hours' : '운영시간'}</strong><br />
                {/* 요일별 시간(hours)을 묶어 보여 주고, 휴관·추정 여부·원문을 아래에 덧붙인다 */}
                {hoursInfo(detailData, isEnglish).lines.map((line) => (
                  <span key={line}>{line}<br /></span>
                ))}
                {hoursInfo(detailData, isEnglish).notes.map((note) => (
                  <small key={note}>{note}<br /></small>
                ))}
              </p>

              <p>
                <strong>{isEnglish ? 'Address' : '주소'}</strong><br />
                {/* 영어 화면: 공식 영문 주소 + 아래에 한국어 주소(택시·길 묻기용). 영문 주소가 없으면 한국어만 */}
                {isEnglish && detailData.address_en ? (
                  <>
                    {detailData.address_en}<br />
                    <small>{detailData.address}</small>
                  </>
                ) : (
                  getDetailValue(detailData, ['address'])
                )}
              </p>

              <p>
                <strong>{isEnglish ? 'Eligible Users' : '이용 대상'}</strong><br />
                {accessText(detailData.access, isEnglish)}
              </p>

              <p>
                <strong>{isEnglish ? 'Source' : '출처'}</strong><br />
                {(isEnglish && detailData.source_info?.name_en) || detailData.source_info?.name || getDetailValue(detailData, ['source'])}
              </p>
            </div>
          )}
        </section>
      )}

      {/* 온보딩 및 설정 화면 */}
      {showSettings && (
        <div style={{
          position: 'fixed',
          inset: 0,
          zIndex: 1000,
          backgroundColor: 'white',
          overflowY: 'auto',
        }}>
          <Onboarding
            initialSettings={settings}
            onSave={saveSettings}
          />
        </div>
      )}
    </div>
  )
}



