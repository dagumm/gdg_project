
import { statusText } from '../lib/status.js'

// 장소 카드 한 장
export default function PlaceCard({ place, lang = 'ko', onClick }) {
  const isEnglish = lang === 'en'
  const name = lang === 'en'
    ? place.name_en || place.name
    : place.name

  // 이용 가능 여부 확인이 필요한 장소인지 검사
  const needsCheck =
    place.access === 'check' ||
    place.hours_confidence === 'weekend_unverified'

  return (
    <button
      type="button"
      onClick={onClick}
      style={{
        display: 'block',
        width: '100%',
        textAlign: 'left',
        padding: '12px 16px',
        border: 'none',
        borderBottom: '1px solid #ddd',
        background: 'white',
        cursor: 'pointer',
      }}
    >
      <div style={{ fontWeight: 'bold' }}>
        {name}

        {/* 확인 필요 뱃지 */}
        {needsCheck && (
          <span
            style={{
              marginLeft: '8px',
              padding: '3px 7px',
              backgroundColor: '#fff0cc',
              color: '#9a6700',
              borderRadius: '8px',
              fontSize: '11px',
              fontWeight: 'normal',
            }}
          >
            {isEnglish ? 'Check first' : '확인 필요'}
          </span>
        )}
      </div>

      <div>
        {isEnglish ? `${place.walk_min} min walk` : `도보 ${place.walk_min}분`}
        {' · '}
        {statusText(place, lang)}
      </div>

      <span>
        {place.indoor
          ? (isEnglish ? 'Indoor' : '실내')
          : (isEnglish ? 'Outdoor' : '실외')}
      </span>
    </button>
  )
}


