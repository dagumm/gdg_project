// API의 status 값을 화면에 보여줄 글자로 바꾼다.
// 기준: 기능 명세서 UX/UI 탭 '표기 체계'

const KO = {
  always: '항상 이용',
  open: '지금 열림',
  openUntil: (t) => `지금 열림 · ${t}까지`,
  closingSoon: (m) => `곧 닫힘 · ${m}분 남음`,
  closed: '닫힘',
  check: '확인 필요',
}

const EN = {
  always: 'Always open',
  open: 'Open now',
  openUntil: (t) => `Open now · until ${t}`,
  closingSoon: (m) => `Closing soon · ${m} min left`,
  closed: 'Closed',
  check: 'Check hours',
}

// "20:00"까지 몇 분 남았는지 (자정을 넘기는 경우도 처리)
function minutesLeft(closesAt, now = new Date()) {
  const [h, m] = closesAt.split(':').map(Number)
  let left = h * 60 + m - (now.getHours() * 60 + now.getMinutes())
  if (left < 0) left += 24 * 60
  return left
}

export function statusText(place, lang = 'ko', now = new Date()) {
  const t = lang === 'en' ? EN : KO
  switch (place.status) {
    case 'always':
      return t.always
    case 'open':
      return place.closes_at ? t.openUntil(place.closes_at) : t.open
    case 'closing_soon':
      return t.closingSoon(minutesLeft(place.closes_at, now))
    case 'closed':
      return t.closed
    default:
      return t.check
  }
}
