// 마이 화면 (와이어프레임 없음): 닉네임·계정, 설정, 로그아웃, 탈퇴. 디자인이 나오면 모양만 바꾼다.
import { useState } from 'react'
import { errorText } from '../lib/api.js'

const TEXT = {
  ko: {
    title: '마이', hello: (n) => `${n}님`, kakao: '카카오 계정',
    settings: '언어 · 선호 조건 · 위치 설정', logout: '로그아웃', delete: '탈퇴하기',
    confirmDelete: '탈퇴하면 저장한 장소와 올린 사진·코멘트가 모두 지워져요. 탈퇴할까요?',
  },
  en: {
    title: 'My', hello: (n) => n, kakao: 'Kakao account',
    settings: 'Language · Preferences · Location', logout: 'Log out', delete: 'Delete account',
    confirmDelete: 'Your saved places, photos and comments will be deleted. Delete your account?',
  },
}

export default function MyScreen({ lang = 'ko', user, onOpenSettings, onLogout, onDeleteAccount }) {
  const t = TEXT[lang === 'en' ? 'en' : 'ko']
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function onDelete() {
    if (!window.confirm(t.confirmDelete)) return
    setBusy(true)
    setError('')
    try {
      await onDeleteAccount()
    } catch (err) {
      setError(errorText(err, lang))
      setBusy(false)
    }
  }

  return (
    <div className="screen">
      <h1 className="page-title">{t.title}</h1>
      <div style={{ padding: '0 var(--page-x)', display: 'flex', flexDirection: 'column', gap: 12 }}>
        {user?.nickname && (
          <section style={{ background: 'var(--color-surface)', borderRadius: 'var(--radius-card)', padding: 20 }}>
            <p style={{ fontSize: 'var(--fs-heading-3)', fontWeight: 600 }}>{t.hello(user.nickname)}</p>
            <p style={{ color: 'var(--color-text-sub)', fontSize: 'var(--fs-caption-1)' }}>
              {user.email || (user.kakao ? t.kakao : '')}
            </p>
          </section>
        )}
        <button type="button" className="btn-secondary" onClick={onOpenSettings}>{t.settings}</button>
        <button type="button" className="btn-secondary" onClick={onLogout}>{t.logout}</button>
        <button type="button" onClick={onDelete} disabled={busy}
          style={{ border: 0, background: 'none', color: 'var(--color-text-sub)', textDecoration: 'underline', padding: 12, fontSize: 'var(--fs-body-3)' }}>
          {t.delete}
        </button>
        {error && <p role="alert" style={{ color: 'var(--color-warning)', textAlign: 'center' }}>{error}</p>}
      </div>
    </div>
  )
}
