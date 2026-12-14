
import { useState } from 'react'

const PREF_OPTIONS = [
  { value: 'indoor', label: { ko: '실내만', en: 'Indoor only' } },
  { value: 'quiet', label: { ko: '조용한 곳', en: 'Quiet place' } },
  { value: 'backrest', label: { ko: '편안한 곳', en: 'With backrests' } },
  { value: 'long_stay', label: { ko: '오래 머물 수 있음', en: 'Long stay' } },
]

const MAX_PREFS = 3

export default function Onboarding({
  initialSettings,
  onSave,
  nickname,
}) {
  const [lang, setLang] = useState(initialSettings.lang || 'ko')

  const [prefs, setPrefs] = useState(() =>
    (initialSettings.prefs || [])
      .filter((value) =>
        PREF_OPTIONS.some((option) => option.value === value)
      )
      .slice(0, MAX_PREFS)
  )

  // 기준 위치
  const [location, setLocation] = useState(
    initialSettings.location || { mode: 'current' }
  )

  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [searchMsg, setSearchMsg] = useState('')

  const isEnglish = lang === 'en'

  const t = isEnglish
    ? {
        title: 'FreeSeat Settings',
        greeting: `Hello, ${nickname || 'there'}!`,
        language: 'Language',
        prefs: 'Preferences',
        save: 'Save',
        location: 'My location',
        placeholder: 'e.g. Anam Station, Korea University',
        search: 'Search',
        useCurrent: 'Use current location',
        usingCurrent: 'Using your current location',
        selected: 'Selected',
        noResult: 'No places found. Try another name.',
        notReady: 'Map is still loading. Try again in a moment.',
        limit: 'You can select up to 3 preferences.',
      }
    : {
        title: 'FreeSeat 설정',
        greeting: `${nickname || '회원'}님 안녕하세요!`,
        language: '언어 선택',
        prefs: '선호 조건',
        save: '저장하기',
        location: '내 위치',
        placeholder: '예: 안암역, 고려대',
        search: '검색',
        useCurrent: '현재 위치 사용',
        usingCurrent: '현재 위치를 사용해요',
        selected: '선택한 위치',
        noResult: '검색 결과가 없어요. 다른 이름으로 찾아보세요.',
        notReady: '지도를 불러오는 중이에요. 잠시 뒤 다시 눌러 주세요.',
        limit: '선호 조건은 최대 3개까지 선택할 수 있어요.',
      }

  // 카카오 장소 검색
  function searchPlace() {
    const q = query.trim()
    if (!q) return

    const kakao = window.kakao

    if (!kakao?.maps) {
      setSearchMsg(t.notReady)
      return
    }

    kakao.maps.load(() => {
      const places = new kakao.maps.services.Places()

      places.keywordSearch(
        q,
        (data, status) => {
          if (status === kakao.maps.services.Status.OK) {
            setResults(data.slice(0, 5))
            setSearchMsg('')
          } else {
            setResults([])
            setSearchMsg(t.noResult)
          }
        },
        {
          location: new kakao.maps.LatLng(37.5863, 127.0292),
          radius: 20000,
        }
      )
    })
  }

  function pickResult(r) {
    setLocation({
      mode: 'manual',
      name: r.place_name,
      lat: Number(r.y),
      lon: Number(r.x),
    })

    setResults([])
    setQuery('')
  }

  // 선호 조건 선택 및 해제
  function togglePref(value) {
    setPrefs((prev) => {
      if (prev.includes(value)) {
        return prev.filter((item) => item !== value)
      }

      if (prev.length >= MAX_PREFS) {
        return prev
      }

      return [...prev, value]
    })
  }

  return (
    <div style={{ padding: '24px' }}>
      <h2>{t.title}</h2>

      <h3>{t.greeting}</h3>

      <h3>{t.language}</h3>

      <button
        type="button"
        onClick={() => setLang('ko')}
        style={{ fontWeight: lang === 'ko' ? 'bold' : 'normal' }}
      >
        한국어
      </button>

      <button
        type="button"
        onClick={() => setLang('en')}
        style={{ fontWeight: lang === 'en' ? 'bold' : 'normal' }}
      >
        English
      </button>

      <h3>{t.location}</h3>

      <form
        onSubmit={(e) => {
          e.preventDefault()
          searchPlace()
        }}
      >
        <input
          type="text"
          value={query}
          placeholder={t.placeholder}
          onChange={(e) => setQuery(e.target.value)}
        />

        <button type="submit">{t.search}</button>
      </form>

      <button
        type="button"
        onClick={() => setLocation({ mode: 'current' })}
        style={{
          fontWeight: location.mode === 'current' ? 'bold' : 'normal',
        }}
      >
        {t.useCurrent}
      </button>

      {searchMsg && <p>{searchMsg}</p>}

      {results.length > 0 && (
        <ul style={{ listStyle: 'none', padding: 0 }}>
          {results.map((r) => (
            <li key={r.id}>
              <button
                type="button"
                onClick={() => pickResult(r)}
                style={{
                  display: 'block',
                  width: '100%',
                  textAlign: 'left',
                }}
              >
                <strong>{r.place_name}</strong>
                <br />
                <small>{r.road_address_name || r.address_name}</small>
              </button>
            </li>
          ))}
        </ul>
      )}

      <p>
        {location.mode === 'manual'
          ? `${t.selected}: ${location.name}`
          : t.usingCurrent}
      </p>

      <h3>{t.prefs}</h3>

      <p>
        {prefs.length}/{MAX_PREFS}
      </p>

      {PREF_OPTIONS.map((option) => {
        const checked = prefs.includes(option.value)
        const disabled = !checked && prefs.length >= MAX_PREFS

        return (
          <label
            key={option.value}
            style={{
              display: 'block',
              marginBottom: '10px',
              opacity: disabled ? 0.5 : 1,
            }}
          >
            <input
              type="checkbox"
              checked={checked}
              disabled={disabled}
              onChange={() => togglePref(option.value)}
            />
            {option.label[lang]}
          </label>
        )
      })}

      <button
        type="button"
        onClick={() => onSave({ lang, prefs, location })}
      >
        {t.save}
      </button>
    </div>
  )
}

