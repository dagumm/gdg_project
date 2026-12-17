// 장소 카드 한 장 (와이어프레임 Home 1·저장 화면 공통).
// 이름 / 도보 · 이용 가능 여부 / 칩: 실내·실외, 확인됨·확인 필요, 누구나
import { statusText } from '../lib/status.js'
import './PlaceCard.css'

export default function PlaceCard({ place, lang = 'ko', onClick }) {
  const isEnglish = lang === 'en'

  const name = isEnglish
    ? place.name_en || place.name
    : place.name

  // 이용 가능 여부 확인이 필요한 장소인지 검사
  const needsCheck =
    place.access === 'check' ||
    place.hours_confidence === 'weekend_unverified'

  // 도보 시간은 기준 위치가 있을 때만 온다
  const walk =
    place.walk_min == null
      ? null
      : isEnglish
        ? `${place.walk_min} min walk`
        : `도보 ${place.walk_min}분`

  return (
    <button type="button" className="place-card" onClick={onClick}>
      <span className="place-card-name">{name}</span>

      <span className="place-card-meta">
        {[walk, statusText(place, lang)].filter(Boolean).join(' · ')}
      </span>

      <span className="place-card-chips">
        <span>
          {place.indoor
            ? (isEnglish ? 'Indoor' : '실내')
            : (isEnglish ? 'Outdoor' : '실외')}
        </span>
        <span className={needsCheck ? 'is-check' : undefined}>
          {needsCheck
            ? (isEnglish ? 'Check first' : '확인 필요')
            : (isEnglish ? 'Verified' : '확인됨')}
        </span>
        {place.access === 'anyone' && (
          <span>{isEnglish ? 'Anyone' : '누구나'}</span>
        )}
      </span>
    </button>
  )
}
