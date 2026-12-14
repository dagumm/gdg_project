// 서버 API 호출 도우미 (12/14 뼈대).
// - 로그인 토큰을 보관하고, auth: true면 Authorization 헤더를 붙인다.
// - 서버 오류는 ApiError로 던진다. err.code는 서버가 준 detail 코드(email_taken 등).
//   화면에서는 errorText(err, lang)으로 한·영 문구를 보여 준다.
// - 401(unauthorized)을 받으면 토큰을 지운다(다시 로그인 필요).

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'https://freeseat.duckdns.org/v1'
).replace(/\/$/, '')

const TOKEN_KEY = 'authToken'

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
}

export class ApiError extends Error {
  constructor(status, code) {
    super(`API ${status}: ${code}`)
    this.status = status
    this.code = code
  }
}

/**
 * api('/places/nearby?lat=..')
 * api('/auth/login', { method: 'POST', body: { email, password } })
 * api('/me', { auth: true })
 * api('/places/lib-1/edits', { method: 'POST', form: formData, auth: true })
 */
export async function api(path, { method = 'GET', body, form, auth = false } = {}) {
  const headers = {}
  if (auth) {
    const token = getToken()
    if (!token) throw new ApiError(401, 'unauthorized')
    headers.Authorization = `Bearer ${token}`
  }
  let payload
  if (form) {
    payload = form // FormData: Content-Type은 브라우저가 정한다
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }

  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { method, headers, body: payload })
  } catch {
    throw new ApiError(0, 'network')
  }

  if (response.status === 204) return null
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const code = typeof data?.detail === 'string' ? data.detail : response.status === 422 ? 'invalid_input' : 'server'
    if (response.status === 401 && auth) clearToken()
    throw new ApiError(response.status, code)
  }
  return data
}

const ERROR_TEXT = {
  ko: {
    network: '인터넷 연결을 확인해 주세요.',
    server: '잠시 후 다시 시도해 주세요.',
    invalid_input: '입력한 내용을 다시 확인해 주세요.',
    email_taken: '이미 가입한 이메일이에요.',
    invalid_credentials: '이메일 또는 비밀번호가 맞지 않아요.',
    unauthorized: '다시 로그인해 주세요.',
    kakao_failed: '카카오 로그인에 실패했어요. 다시 시도해 주세요.',
    kakao_not_configured: '지금은 카카오 로그인을 쓸 수 없어요.',
    bad_redirect_uri: '카카오 로그인 설정을 확인해 주세요.',
    auth_not_configured: '지금은 로그인을 쓸 수 없어요.',
    place_not_found: '장소를 찾을 수 없어요.',
    empty_edit: '수정할 내용을 하나 이상 입력해 주세요.',
    comment_too_long: '코멘트는 100자까지 쓸 수 있어요.',
    hours_too_long: '운영시간은 100자까지 쓸 수 있어요.',
    source_too_long: '출처는 100자까지 쓸 수 있어요.',
    unknown_amenities: '편의 요소를 다시 골라 주세요.',
    too_many_photos: '사진은 4장까지 올릴 수 있어요.',
    photo_too_large: '사진 한 장은 8MB까지 올릴 수 있어요.',
    unsupported_photo: 'JPG·PNG·WebP 사진만 올릴 수 있어요.',
    rate_limited: '요청이 너무 많아요. 잠시 후 다시 시도해 주세요.',
  },
  en: {
    network: 'Please check your internet connection.',
    server: 'Please try again in a moment.',
    invalid_input: 'Please check what you entered.',
    email_taken: 'This email is already registered.',
    invalid_credentials: 'Email or password is incorrect.',
    unauthorized: 'Please log in again.',
    kakao_failed: 'Kakao login failed. Please try again.',
    kakao_not_configured: 'Kakao login is not available right now.',
    bad_redirect_uri: 'Kakao login is not set up correctly.',
    auth_not_configured: 'Login is not available right now.',
    place_not_found: 'Place not found.',
    empty_edit: 'Please fill in at least one item.',
    comment_too_long: 'Comments can be up to 100 characters.',
    hours_too_long: 'Hours can be up to 100 characters.',
    source_too_long: 'Source can be up to 100 characters.',
    unknown_amenities: 'Please choose the amenities again.',
    too_many_photos: 'You can upload up to 4 photos.',
    photo_too_large: 'Each photo can be up to 8MB.',
    unsupported_photo: 'Only JPG, PNG and WebP photos are supported.',
    rate_limited: 'Too many requests. Please try again soon.',
  },
}

export function errorText(err, lang = 'ko') {
  const table = ERROR_TEXT[lang === 'en' ? 'en' : 'ko']
  const code = err?.status === 429 ? 'rate_limited' : err?.code
  return table[code] || table.server
}
