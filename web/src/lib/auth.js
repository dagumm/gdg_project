// 로그인 흐름 도우미 (와이어프레임 Onboarding_Login).
// 이메일 가입·로그인, 카카오 로그인(다녀오기), 내 정보, 로그아웃·탈퇴.
// 성공하면 토큰을 저장하고 { user, isNew }를 돌려준다. isNew면 온보딩으로 보낸다.
import { api, clearToken, setToken } from './api.js'
import { clearRecommended, clearSavedCache } from './saved.js'

const KAKAO_STATE_KEY = 'kakaoState'

// 카카오가 돌려보낼 주소: 지금 웹앱의 첫 화면(서버에 등록된 주소와 같아야 한다)
function redirectUri() {
  return `${window.location.origin}/`
}

// 다른 계정의 저장·추천 기록이 섞이지 않게 비운다
function forgetUserData() {
  clearSavedCache()
  clearRecommended()
}

function done(result) {
  forgetUserData()
  setToken(result.token)
  return { user: result.user, isNew: Boolean(result.is_new) }
}

export async function signup({ email, password, nickname }) {
  return done(await api('/auth/signup', { method: 'POST', body: { email, password, nickname } }))
}

export async function login({ email, password }) {
  return done(await api('/auth/login', { method: 'POST', body: { email, password } }))
}

// 카카오 로그인 화면으로 보낸다. 돌아오면 finishKakaoLogin()이 마무리한다
export async function startKakaoLogin() {
  const state = crypto.randomUUID().replaceAll('-', '')
  sessionStorage.setItem(KAKAO_STATE_KEY, state)
  const params = new URLSearchParams({ redirect_uri: redirectUri(), state })
  const { url } = await api(`/auth/kakao/url?${params}`)
  window.location.assign(url)
}

/**
 * 카카오에서 돌아온 경우(주소에 ?code= 또는 ?error=)면 로그인을 마무리한다.
 * - 카카오에서 돌아온 게 아니면 null
 * - 사용자가 취소했거나 state가 다르면 { cancelled: true } 또는 오류를 던진다
 * 어떤 경우든 주소의 ?code=...는 지운다(새로고침·공유 때 다시 쓰이지 않게).
 */
export async function finishKakaoLogin() {
  const params = new URLSearchParams(window.location.search)
  const code = params.get('code')
  const error = params.get('error')
  if (!code && !error) return null

  const expected = sessionStorage.getItem(KAKAO_STATE_KEY)
  sessionStorage.removeItem(KAKAO_STATE_KEY)
  window.history.replaceState(null, '', `${window.location.pathname}${window.location.hash}`)

  if (error) return { cancelled: true }
  if (!expected || params.get('state') !== expected) {
    const err = new Error('state mismatch')
    err.code = 'kakao_failed'
    throw err
  }
  return done(await api('/auth/kakao', { method: 'POST', body: { code, redirect_uri: redirectUri() } }))
}

export function fetchMe() {
  return api('/me', { auth: true })
}

// 언어·선호 조건·닉네임을 서버에 맞춘다
export function updateMe(fields) {
  return api('/me', { method: 'PATCH', body: fields, auth: true })
}

export function logout() {
  clearToken()
  forgetUserData()
}

export async function deleteAccount() {
  await api('/me', { method: 'DELETE', auth: true })
  clearToken()
  forgetUserData()
}
