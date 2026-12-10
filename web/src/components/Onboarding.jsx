
import { useState } from 'react'

export default function Onboarding({ initialSettings, onSave }) {
  const [lang, setLang] = useState(initialSettings.lang || 'ko')
  const [prefs, setPrefs] = useState(initialSettings.prefs || [])

  // 고르는 중인 언어로 바로 문구를 바꿔 보여 준다
  const isEnglish = lang === 'en'
  const t = isEnglish
    ? { title: 'FreeSeat Settings', language: 'Language', prefs: 'Preferences', save: 'Save' }
    : { title: 'FreeSeat 설정', language: '언어 선택', prefs: '선호 조건', save: '저장하기' }

  const options = [
    { value: 'indoor', label: isEnglish ? 'Indoor' : '실내' },
    { value: 'quiet', label: isEnglish ? 'Quiet place' : '조용한 곳' },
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
      <h2>{t.title}</h2>

      <h3>{t.language}</h3>

      <button
        onClick={() => setLang('ko')}
        style={{ fontWeight: lang === 'ko' ? 'bold' : 'normal' }}
      >
        한국어
      </button>

      <button
        onClick={() => setLang('en')}
        style={{ fontWeight: lang === 'en' ? 'bold' : 'normal' }}
      >
        English
      </button>

      <h3>{t.prefs}</h3>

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
        {t.save}
      </button>
    </div>
  )
}
