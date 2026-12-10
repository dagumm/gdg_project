// 상세 화면의 운영시간 문구를 만든다.
// API의 hours(요일별 시간)를 "월–금 09:00–18:00 / 토·일 휴무"처럼 묶고,
// 휴관 규칙·공휴일·정보의 정확도(hours_confidence)를 함께 알려 준다.

const DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
const KO = ['월', '화', '수', '목', '금', '토', '일']
const EN = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

function dayLabel(start, end, names, isEnglish) {
  if (start === end) return names[start]
  if (end === start + 1) return `${names[start]}${isEnglish ? ', ' : '·'}${names[end]}`
  return `${names[start]}–${names[end]}`
}

// 요일별 시간을 같은 시간끼리 이어지는 요일로 묶는다
function weeklyLines(hours, isEnglish) {
  const names = isEnglish ? EN : KO
  const closed = isEnglish ? 'Closed' : '휴무'
  const keys = DAYS.map((d) =>
    (hours[d] || []).map(([a, b]) => `${a}–${b}`).join(', ')
  )

  const lines = []
  let start = 0
  for (let i = 1; i <= DAYS.length; i++) {
    if (i === DAYS.length || keys[i] !== keys[start]) {
      lines.push(`${dayLabel(start, i - 1, names, isEnglish)} ${keys[start] || closed}`)
      start = i
    }
  }
  return lines
}

// 반환: { lines: 운영시간 줄들, notes: 함께 보여 줄 안내 줄들 }
export function hoursInfo(place, isEnglish) {
  const lines = []
  const notes = []
  const conf = place.hours_confidence

  if (conf === 'always') {
    lines.push(isEnglish ? 'Open 24 hours' : '24시간 이용 가능')
  } else if (place.hours) {
    lines.push(...weeklyLines(place.hours, isEnglish))
  } else {
    lines.push(isEnglish ? 'No hours information' : '운영시간 정보 없음')
  }

  if (place.closed_rule) {
    notes.push(isEnglish ? `Closed: ${place.closed_rule}` : `휴관: ${place.closed_rule}`)
  }
  if (place.holiday_closed) {
    notes.push(isEnglish ? 'Closed on public holidays' : '법정 공휴일 휴관')
  }
  if (conf === 'type_default') {
    notes.push(
      isEnglish
        ? 'Estimated from typical hours for this type of facility. Please check before visiting.'
        : '공식 운영시간이 없어 같은 종류 시설의 기본 시간으로 추정했어요. 방문 전 확인해 주세요.'
    )
  } else if (conf === 'weekend_unverified') {
    notes.push(isEnglish ? 'Weekend hours are not confirmed.' : '주말 운영 여부는 확인되지 않았어요.')
  } else if (conf === 'unknown') {
    notes.push(isEnglish ? 'Please check hours before visiting.' : '방문 전 운영시간을 확인해 주세요.')
  }
  if (place.raw_hours) {
    notes.push(isEnglish ? `Original notice: ${place.raw_hours}` : `원문: ${place.raw_hours}`)
  }

  return { lines, notes }
}
