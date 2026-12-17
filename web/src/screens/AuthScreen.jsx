// 로그인 화면 (와이어프레임 Onboarding_Login): 로고 + Sign up / Log in / 카카오 간편 로그인.
// Sign up·Log in을 누르면 이메일 입력 화면(와이어프레임 없음, 같은 회색 스타일)으로 바뀐다.
import { useState } from 'react'
import Logo from '../components/Logo.jsx'
import { errorText } from '../lib/api.js'
import { login, signup, startKakaoLogin } from '../lib/auth.js'
import './AuthScreen.css'

const TEXT = {
  ko: {
    signup: '회원가입', login: '로그인', kakao: '카카오 간편 로그인',
    email: '이메일', password: '비밀번호', nickname: '닉네임',
    passwordHint: '8자 이상', nicknameHint: '앱에서 부를 이름 (20자까지)',
    back: '뒤로', submitSignup: '가입하기', submitLogin: '로그인',
    toLogin: '이미 계정이 있어요', toSignup: '처음이에요',
    busy: '잠시만요…',
  },
  en: {
    signup: 'Sign up', login: 'Log in', kakao: 'Log in with Kakao',
    email: 'Email', password: 'Password', nickname: 'Nickname',
    passwordHint: 'At least 8 characters', nicknameHint: 'What we call you (up to 20)',
    back: 'Back', submitSignup: 'Sign up', submitLogin: 'Log in',
    toLogin: 'I already have an account', toSignup: "I'm new here",
    busy: 'Just a moment…',
  },
}

export default function AuthScreen({ lang = 'ko', initialError = '', onDone }) {
  const t = TEXT[lang === 'en' ? 'en' : 'ko']
  const [mode, setMode] = useState('choose') // choose | signup | login
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [nickname, setNickname] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(initialError)

  function go(next) {
    setMode(next)
    setError('')
  }

  async function onKakao() {
    setBusy(true)
    setError('')
    try {
      await startKakaoLogin() // 카카오 화면으로 넘어간다
    } catch (err) {
      setError(errorText(err, lang))
      setBusy(false)
    }
  }

  async function onSubmit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const result = mode === 'signup'
        ? await signup({ email: email.trim(), password, nickname: nickname.trim() })
        : await login({ email: email.trim(), password })
      onDone(result)
    } catch (err) {
      setError(errorText(err, lang))
      setBusy(false)
    }
  }

  if (mode === 'choose') {
    return (
      <div className="auth">
        <div className="auth-logo">
          <Logo />
          <p className="auth-name">Free Seat</p>
        </div>
        <div className="auth-actions">
          {error && <p className="auth-error" role="alert">{error}</p>}
          <button type="button" className="auth-btn is-main" onClick={() => go('signup')} disabled={busy}>{t.signup}</button>
          <button type="button" className="auth-btn" onClick={() => go('login')} disabled={busy}>{t.login}</button>
          <button type="button" className="auth-btn is-kakao" onClick={onKakao} disabled={busy}>{busy ? t.busy : t.kakao}</button>
        </div>
      </div>
    )
  }

  const isSignup = mode === 'signup'
  return (
    <form className="auth auth-form" onSubmit={onSubmit}>
      <button type="button" className="auth-back" onClick={() => go('choose')}>‹ {t.back}</button>
      <h1 className="auth-title">{isSignup ? t.signup : t.login}</h1>

      <label className="auth-field">
        <span>{t.email}</span>
        <input type="email" autoComplete="email" required maxLength={254}
          value={email} onChange={(e) => setEmail(e.target.value)} />
      </label>
      <label className="auth-field">
        <span>{t.password}</span>
        <input type="password" required maxLength={72}
          minLength={isSignup ? 8 : undefined}
          autoComplete={isSignup ? 'new-password' : 'current-password'}
          placeholder={isSignup ? t.passwordHint : undefined}
          value={password} onChange={(e) => setPassword(e.target.value)} />
      </label>
      {isSignup && (
        <label className="auth-field">
          <span>{t.nickname}</span>
          <input type="text" autoComplete="nickname" required maxLength={20}
            placeholder={t.nicknameHint}
            value={nickname} onChange={(e) => setNickname(e.target.value)} />
        </label>
      )}

      {error && <p className="auth-error" role="alert">{error}</p>}

      <div className="auth-bottom">
        <button type="submit" className="btn-primary" disabled={busy}>
          {busy ? t.busy : isSignup ? t.submitSignup : t.submitLogin}
        </button>
        <button type="button" className="auth-switch" onClick={() => go(isSignup ? 'login' : 'signup')}>
          {isSignup ? t.toLogin : t.toSignup}
        </button>
      </div>
    </form>
  )
}
