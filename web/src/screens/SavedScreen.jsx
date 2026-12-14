// 저장 화면 (와이어프레임 Home 5: 저장한 장소 / 추천 장소 탭). 다음 PR에서 채운다.
export default function SavedScreen({ lang = 'ko' }) {
  const isEnglish = lang === 'en'
  return (
    <div className="screen">
      <h1 className="page-title">{isEnglish ? 'Saved' : '저장'}</h1>
      <p className="empty">{isEnglish ? 'Coming soon.' : '준비 중이에요.'}</p>
    </div>
  )
}
