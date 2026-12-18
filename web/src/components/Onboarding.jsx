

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

  const [location, setLocation] = useState(
    initialSettings.location || { mode: 'current' }
  )

  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [searchMsg, setSearchMsg] = useState('')

  const isEnglish = lang === 'en'

  const t = isEnglish
    ? {
        greeting: `Hello, ${nickname || 'there'}!`,
        subtitle: 'You can change these settings anytime.',
        language: 'Language',
        prefs: 'Preferences',
        save: 'Get Started',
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
        greeting: `${nickname || '회원'}님 안녕하세요`,
        subtitle: '설정에서 언제든 바꿀 수 있어요.',
        language: '언어',
        prefs: '선호 조건',
        save: '시작하기',
        location: '위치',
        placeholder: '예: 안암역, 고려대',
        search: '검색',
        useCurrent: '현재 위치 사용',
        usingCurrent: '현재 위치를 사용해요',
        selected: '선택한 위치',
        noResult: '검색 결과가 없어요. 다른 이름으로 찾아보세요.',
        notReady: '지도를 불러오는 중이에요. 잠시 뒤 다시 눌러 주세요.',
        limit: '선호 조건은 최대 3개까지 선택할 수 있어요.',
      }

  const sectionStyle = {
    marginBottom: '28px',
  }

  const headingStyle = {
    fontSize: '18px',
    fontWeight: '700',
    marginBottom: '14px',
    color: 'var(--color-text)',
  }

  const baseButtonStyle = {
    border: '1px solid var(--color-unselected-line)',
    borderRadius: 'var(--radius-button)',
    padding: '14px',
    fontSize: '16px',
    cursor: 'pointer',
    fontFamily: 'var(--font)',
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
    <div
      style={{
        minHeight: '100vh',
        boxSizing: 'border-box',
        padding: '32px 24px 110px',
        background: 'var(--color-bg)',
        color: 'var(--color-text)',
        fontFamily: 'var(--font)',
        position: 'relative',
      }}
    >
      {/* 상단 인사말 */}
      <header style={{ marginBottom: '36px' }}>
        <h1
          style={{
            fontSize: 'var(--fs-heading-1)',
            fontWeight: '800',
            margin: '0 0 10px',
            lineHeight: 1.4,
          }}
        >
          {t.greeting}
        </h1>

        <p
          style={{
            fontSize: 'var(--fs-body-3)',
            color: 'var(--color-text-sub)',
            margin: 0,
          }}
        >
          {t.subtitle}
        </p>
      </header>

      {/* 1. 언어 */}
      <section style={sectionStyle}>
        <h2 style={headingStyle}>1. {t.language}</h2>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: '1fr 1fr',
            gap: '12px',
          }}
        >
          {[
            { value: 'ko', label: '한국어' },
            { value: 'en', label: 'English' },
          ].map((item) => {
            const selected = lang === item.value

            return (
              <button
                key={item.value}
                type="button"
                onClick={() => setLang(item.value)}
                aria-pressed={selected}
                style={{
                  ...baseButtonStyle,
                  minHeight: '54px',
                  background: selected
                    ? 'var(--color-selected)'
                    : 'var(--color-unselected)',
                  color: selected
                    ? 'var(--color-on-selected)'
                    : 'var(--color-on-unselected)',
                  borderColor: selected
                    ? 'var(--color-selected)'
                    : 'var(--color-line)',
                  fontWeight: selected ? '700' : '500',
                }}
              >
                {item.label}
              </button>
            )
          })}
        </div>
      </section>

      {/* 2. 선호 조건 */}
      <section style={sectionStyle}>
        <h2 style={headingStyle}>2. {t.prefs}</h2>

        <p
          style={{
            fontSize: '13px',
            color: 'var(--color-text-sub)',
            marginBottom: '14px',
          }}
        >
          {prefs.length}/{MAX_PREFS}
        </p>

        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            gap: '10px',
          }}
        >
          {PREF_OPTIONS.map((option) => {
            const checked = prefs.includes(option.value)
            const disabled = !checked && prefs.length >= MAX_PREFS

            return (
              <button
                key={option.value}
                type="button"
                disabled={disabled}
                aria-pressed={checked}
                onClick={() => togglePref(option.value)}
                style={{
                  border: checked
                    ? '1px solid var(--color-selected)'
                    : '1px solid var(--color-unselected-line)',
                  borderRadius: 'var(--radius-pill)',
                  padding: '11px 18px',
                  background: checked
                    ? 'var(--color-selected)'
                    : 'var(--color-unselected)',
                  color: checked
                    ? 'var(--color-on-selected)'
                    : 'var(--color-on-unselected)',
                  fontSize: '14px',
                  fontWeight: checked ? '700' : '500',
                  cursor: disabled ? 'not-allowed' : 'pointer',
                  opacity: disabled ? 0.5 : 1,
                  fontFamily: 'var(--font)',
                }}
              >
                {option.label[lang]}
              </button>
            )
          })}
        </div>

        {prefs.length >= MAX_PREFS && (
          <p
            style={{
              fontSize: '12px',
              color: 'var(--color-text-sub)',
              marginTop: '12px',
            }}
          >
            {t.limit}
          </p>
        )}
      </section>

      {/* 3. 위치 */}
      <section style={sectionStyle}>
        <h2 style={headingStyle}>3. {t.location}</h2>

        <form
          onSubmit={(e) => {
            e.preventDefault()
            searchPlace()
          }}
          style={{
            display: 'flex',
            gap: '8px',
          }}
        >
          <input
            type="text"
            value={query}
            placeholder={t.placeholder}
            onChange={(e) => setQuery(e.target.value)}
            style={{
              flex: 1,
              minWidth: 0,
              padding: '13px',
              border: '1px solid var(--color-line)',
              borderRadius: 'var(--radius-button)',
              fontSize: '14px',
              background: 'var(--color-bg)',
              fontFamily: 'var(--font)',
            }}
          />

          <button
            type="submit"
            style={{
              ...baseButtonStyle,
              background: 'var(--color-unselected)',
              color: 'var(--color-on-unselected)',
              borderColor: 'var(--color-unselected-line)',
            }}
          >
            {t.search}
          </button>
        </form>

        <button
          type="button"
          onClick={() => setLocation({ mode: 'current' })}
          style={{
            ...baseButtonStyle,
            width: '100%',
            marginTop: '10px',
            background:
              location.mode === 'current'
                ? 'var(--color-selected)'
                : 'var(--color-unselected)',
            color:
              location.mode === 'current'
                ? 'var(--color-on-selected)'
                : 'var(--color-on-unselected)',
            borderColor:
              location.mode === 'current'
                ? 'var(--color-selected)'
                : 'var(--color-unselected-line)',
            fontWeight: location.mode === 'current' ? '700' : '500',
          }}
        >
          {t.useCurrent}
        </button>

        {searchMsg && (
          <p style={{ fontSize: '13px', color: 'var(--color-text-sub)' }}>
            {searchMsg}
          </p>
        )}

        {results.length > 0 && (
          <ul
            style={{
              listStyle: 'none',
              padding: 0,
              marginTop: '12px',
            }}
          >
            {results.map((r) => (
              <li key={r.id} style={{ marginBottom: '8px' }}>
                <button
                  type="button"
                  onClick={() => pickResult(r)}
                  style={{
                    ...baseButtonStyle,
                    display: 'block',
                    width: '100%',
                    textAlign: 'left',
                    background: 'var(--color-surface-sub)',
                    color: 'var(--color-text)',
                  }}
                >
                  <strong>{r.place_name}</strong>
                  <br />
                  <small style={{ color: 'var(--color-text-sub)' }}>
                    {r.road_address_name || r.address_name}
                  </small>
                </button>
              </li>
            ))}
          </ul>
        )}

        <p
          style={{
            padding: '14px',
            background: 'var(--color-surface)',
            borderRadius: 'var(--radius-button)',
            fontSize: '13px',
            color: 'var(--color-text-sub)',
            marginTop: '14px',
          }}
        >
          {location.mode === 'manual'
            ? `${t.selected}: ${location.name}`
            : t.usingCurrent}
        </p>
      </section>

      {/* 하단 시작하기 버튼 */}
      <div
        style={{
          position: 'fixed',
          bottom: 0,
          left: 0,
          width: '100%',
          boxSizing: 'border-box',
          padding: '16px 24px',
          background: 'var(--color-bg)',
          borderTop: '1px solid var(--color-line)',
        }}
      >
        <button
          type="button"
          onClick={() => onSave({ lang, prefs, location })}
          style={{
            width: '100%',
            padding: '17px',
            border: 'none',
            borderRadius: 'var(--radius-button)',
            background: 'var(--color-primary)',
            color: 'var(--color-on-primary)',
            fontSize: '16px',
            fontWeight: '700',
            cursor: 'pointer',
            fontFamily: 'var(--font)',
          }}
        >
          {t.save}
        </button>
      </div>
    </div>
  )
}
