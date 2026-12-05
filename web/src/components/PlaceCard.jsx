import { statusText } from '../lib/status.js'

// 장소 카드 한 장. 디자인(12/12)이 나오면 이 파일의 style만 바꾸면 된다.
// 카드에 넣는 것(기능 명세서): 장소명, 도보 시간, 이용 상태, 실내/실외
export default function PlaceCard({ place, lang = 'ko', onClick }) {
  // 영어 화면이면 영어 이름, 없으면 한국어 이름
  const name = lang === 'en' ? place.name_en || place.name : place.name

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
      <div style={{ fontWeight: 'bold' }}>{name}</div>
      <div>
        도보 {place.walk_min}분 · {statusText(place, lang)}
      </div>

      {/* TODO(채영): 실내/실외 표시하기
          place.indoor 가 true 면 '실내', false 면 '실외' 글자를 보여주면 돼.
          힌트: {place.indoor ? '실내' : '실외'} */}
            <span>{place.indoor ? '실내' : '실외'}</span>
    </button>
  )
}
