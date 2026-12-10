
import { useState } from 'react'

export default function Onboarding({ initialSettings, onSave }) {
  const [lang, setLang] = useState(initialSettings.lang || 'ko')
  const [prefs, setPrefs] = useState(initialSettings.prefs || [])

  const options = [
    { value: 'indoor', label: '실내' },
    { value: 'quiet', label: '조용한 곳' },
  ]

  function togglePref(value) {
    setPrefs((prev) =>
      prev.includes(value)
        ? prev.filter((item) => item !== value)
        : [...prev, value]
    )
  }

  return (
    <div style={{ padding: '24px' }}>
      <h2>FreeSeat 설정</h2>

      <h3>언어 선택</h3>

      <button onClick={() => setLang('ko')}>
        한국어
      </button>

      <button onClick={() => setLang('en')}>
        English
      </button>

      <h3>선호 조건</h3>

      {options.map((option) => (
        <label key={option.value} style={{ display: 'block' }}>
          <input
            type="checkbox"
            checked={prefs.includes(option.value)}
            onChange={() => togglePref(option.value)}
          />
          {option.label}
        </label>
      ))}

      <button onClick={() => onSave({ lang, prefs })}>
        저장하기
      </button>
    </div>
  )
}
