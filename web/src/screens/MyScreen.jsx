// 마이 화면 (와이어프레임 없음: 닉네임, 언어, 로그아웃, 탈퇴). 다음 PR에서 채운다.
export default function MyScreen({ lang = 'ko', onOpenSettings }) {
  const isEnglish = lang === 'en'
  return (
    <div className="screen">
      <h1 className="page-title">{isEnglish ? 'My' : '마이'}</h1>
      <div style={{ padding: '0 var(--page-x)' }}>
        <button type="button" className="btn-secondary" onClick={onOpenSettings}>
          {isEnglish ? 'Language · Preferences · Location' : '언어 · 선호 조건 · 위치 설정'}
        </button>
      </div>
      <p className="empty">{isEnglish ? 'Account features coming soon.' : '계정 기능은 준비 중이에요.'}</p>
    </div>
  )
}
