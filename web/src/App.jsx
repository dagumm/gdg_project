
// 앱 뼈대: 스플래시 → 로그인 → (새 사용자면) 온보딩 → 하단 탭(저장 · 홈 · 마이).
// 화면은 screens/ 아래 파일 하나씩. 지금 탭은 주소 #/home, #/saved, #/my에 맞춰 둬서
// 휴대폰 뒤로 가기와 새로고침에도 같은 탭이 열린다.
// 추천 결과는 홈 위에 별도 화면으로 표시한다.
import { useEffect, useRef, useState } from 'react'
import Onboarding from './components/Onboarding.jsx'
import TabBar from './components/TabBar.jsx'
import SplashScreen from './screens/SplashScreen.jsx'
import AuthScreen from './screens/AuthScreen.jsx'
import HomeScreen from './screens/HomeScreen.jsx'
import RecommendationResultScreen from './screens/RecommendationResultScreen.jsx'
import SavedScreen from './screens/SavedScreen.jsx'
import MyScreen from './screens/MyScreen.jsx'
import { DEFAULT_SETTINGS, readSettings, writeSettings } from './lib/settings.js'
import { api, errorText, getToken } from './lib/api.js'
import { rememberRecommended } from './lib/saved.js'
import { deleteAccount, fetchMe, finishKakaoLogin, logout, updateMe } from './lib/auth.js'

const TAB_IDS = ['saved', 'home', 'my']
const SERVER_PREFS = ['indoor', 'quiet', 'backrest', 'long_stay'] // 서버가 아는 선호 조건
const SPLASH_MIN_MS = 700

function tabFromHash() {
  const id = window.location.hash.replace(/^#\/?/, '')
  return TAB_IDS.includes(id) ? id : 'home'
}

// 브라우저 탭이 열려 있는 동안 같은 세션 ID를 이벤트에 사용한다.
function getSessionId() {
  const key = 'freeSeatSessionId'
  let id = sessionStorage.getItem(key)
  if (!id) {
    id = `s-${crypto.randomUUID().replaceAll('-', '')}`
    sessionStorage.setItem(key, id)
  }
  return id
}

async function sendEvent(name, props = {}) {
  try {
    await api('/events', {
      method: 'POST',
      body: { events: [{ name, session_id: getSessionId(), ...props }] },
    })
  } catch (err) {
    // 이벤트 기록 실패가 사용자 화면을 막지 않게 한다.
    console.warn('이벤트 기록 실패:', name, err)
  }
}

async function getGeoPermission() {
  if (!navigator.geolocation) return 'denied'
  try {
    if (!navigator.permissions?.query) return 'prompt'
    const permission = await navigator.permissions.query({ name: 'geolocation' })
    return permission.state
  } catch {
    return 'prompt'
  }
}

// 앱을 열 때 한 번만: 카카오에서 돌아왔으면 마무리, 아니면 저장된 토큰으로 내 정보 확인.
// (개발 모드 StrictMode가 effect를 두 번 불러도 카카오 코드는 한 번만 쓰이게 모듈에 보관)
let bootPromise = null
function boot() {
  bootPromise ??= (async () => {
    try {
      const kakao = await finishKakaoLogin()
      if (kakao?.user) return { auth: kakao }
      if (kakao?.cancelled) return { user: null }
    } catch (err) {
      return { user: null, error: err }
    }
    if (!getToken()) return { user: null }
    try {
      return { user: await fetchMe() }
    } catch {
      // 401이면 토큰이 지워져 로그인 화면으로. 인터넷이 잠깐 안 될 때는 로그인 상태로 둔다
      return { user: getToken() ? {} : null }
    }
  })()
  return bootPromise
}

export default function App() {
  const [booting, setBooting] = useState(true)
  const [user, setUser] = useState(null)
  const [authError, setAuthError] = useState(null)
  const [settings, setSettings] = useState(() => readSettings() || DEFAULT_SETTINGS)
  const [showSettings, setShowSettings] = useState(() => !readSettings())
  const [tab, setTab] = useState(tabFromHash)
  const [showRecommendation, setShowRecommendation] = useState(false)

  // 추천 결과
  const [recommendedPlaces, setRecommendedPlaces] = useState([])
  const [recommendLoading, setRecommendLoading] = useState(false)
  const [recommendError, setRecommendError] = useState('')
  const [recommendFallback, setRecommendFallback] = useState(false)
  const [currentSituation, setCurrentSituation] = useState(null)
  const [recommendStartedAt, setRecommendStartedAt] = useState(0)
  const appOpenSent = useRef(false)

  useEffect(() => {
    const onHash = () => setTab(tabFromHash())
    const onPopState = () => {
      setShowRecommendation(false)
      setTab(tabFromHash())
    }
    window.addEventListener('hashchange', onHash)
    window.addEventListener('popstate', onPopState)
    return () => {
      window.removeEventListener('hashchange', onHash)
      window.removeEventListener('popstate', onPopState)
    }
  }, [])

  useEffect(() => {
    let alive = true
    const started = Date.now()
    boot().then(async (result) => {
      await new Promise((r) => setTimeout(r, Math.max(0, SPLASH_MIN_MS - (Date.now() - started))))
      if (!alive) return
      if (result.auth) onAuthDone(result.auth)
      else setUser(result.user)
      if (result.error) setAuthError(result.error)
      setBooting(false)
    })
    return () => { alive = false }
  }, []) // 앱을 열 때 한 번만

  // 앱 첫 진입 이벤트는 로그인한 사용자의 언어와 위치 권한 상태로 한 번 기록한다.
  useEffect(() => {
    if (booting || appOpenSent.current) return
    appOpenSent.current = true
    getGeoPermission().then((geo) => sendEvent('app_open', { lang: settings.lang, geo }))
  }, [booting, settings.lang])

  // 로그인·가입 성공: 새 사용자는 온보딩, 기존 사용자는 서버에 저장된 언어·선호 조건을 이어서 쓴다
  function onAuthDone({ user: me, isNew }) {
    setUser(me)
    setAuthError(null)
    if (isNew) {
      setShowSettings(true)
      return
    }
    const local = readSettings()
    setSettings(writeSettings({
      lang: me.lang || local?.lang || 'ko',
      prefs: me.prefs ?? local?.prefs ?? [],
      location: local?.location,
    }))
    setShowSettings(false)
  }

  function saveSettings(newSettings) {
    const saved = writeSettings(newSettings)
    setSettings(saved)
    setShowSettings(false)
    // 로그인 상태면 언어·선호 조건을 서버에도 맞춘다(실패해도 이 기기 설정은 유지)
    const prefs = saved.prefs.filter((p) => SERVER_PREFS.includes(p)).slice(0, 3)
    updateMe({ lang: saved.lang, prefs }).then(setUser).catch(() => {})
  }

  function goTab(id) {
    setShowRecommendation(false)
    window.location.hash = `/${id}`
    window.scrollTo(0, 0)
  }

  function onLogout() {
    logout()
    setUser(null)
  }

  async function onDeleteAccount() {
    await deleteAccount()
    setUser(null)
  }

  function closeRecommendation() {
    if (window.history.state?.screen === 'recommend') {
      window.history.back()
    } else {
      setShowRecommendation(false)
      window.location.hash = '/home'
    }
  }

  if (booting) return <SplashScreen />

  if (!user) {
    return (
      <AuthScreen
        lang={settings.lang}
        initialError={authError ? errorText(authError, settings.lang) : ''}
        onDone={onAuthDone}
      />
    )
  }

  // 처음 가입했거나 설정을 바꾸는 중이면 온보딩 화면만 보여 준다(그동안 장소 API는 부르지 않는다)
  if (showSettings) {
    return (
      <Onboarding
        initialSettings={settings}
        onSave={saveSettings}
        nickname={user.nickname}
      />
    )
  }

  const openSettings = () => setShowSettings(true)

  // 상황 버튼(빠르게 앉기·공부·따뜻한 공간) → AI 추천 → 별도 결과 화면. lat, lon은 홈의 기준 위치
  async function onSituation(situation, lat, lon) {
    const startedAt = Date.now()
    setCurrentSituation(situation)
    setRecommendStartedAt(startedAt)
    setRecommendLoading(true)
    setRecommendError('')
    setRecommendFallback(false)
    setRecommendedPlaces([])
    setShowRecommendation(true)
    window.history.pushState({ screen: 'recommend' }, '', '#/recommend')

    try {
      const data = await api('/recommend', {
        method: 'POST',
        body: {
          situation,
          lat,
          lon,
          lang: settings.lang,
          prefs: settings.prefs.filter((p) => SERVER_PREFS.includes(p)),
        },
      })
      const places = data?.places ?? []
      const fallback = Boolean(data?.fallback)

      setRecommendedPlaces(places)
      setRecommendFallback(fallback)
      rememberRecommended(situation, places)

      await sendEvent('situation_click', { situation, fallback })
      await sendEvent('results_shown', {
        screen: 'recommend',
        count: places.length,
        ms: Math.min(Date.now() - startedAt, 60000),
      })
      if (places.length === 0) {
        await sendEvent('empty_result', { screen: 'recommend', lat, lon })
      }
    } catch (err) {
      setRecommendedPlaces([])
      setRecommendError(errorText(err, settings.lang))
      await sendEvent('situation_click', { situation })
    } finally {
      setRecommendLoading(false)
    }
  }

  function onCardOpen(place, rank) {
    sendEvent('card_open', { place_id: place.id, rank })
  }

  // 홈에서 주변 장소를 다 불러왔을 때: 결과 표시(첫 카드까지 시간), 0건이면 빈 결과
  function onHomeResults(count, ms, lat, lon) {
    sendEvent('results_shown', {
      screen: 'home',
      count: Math.min(count, 100),
      ms: Math.min(ms, 60000),
    })
    if (count === 0) {
      sendEvent('empty_result', { screen: 'home', lat, lon })
    }
  }

  function onNavigateClick(place) {
    sendEvent('navigate_click', { place_id: place.id, map_app: 'kakao' })
  }

  return (
    <>
      {tab === 'home' && (
        <HomeScreen
          settings={settings}
          onOpenSettings={openSettings}
          nickname={user.nickname}
          onSituation={onSituation}
          onCardOpen={onCardOpen}
          onNavigateClick={onNavigateClick}
          onResultsShown={onHomeResults}
        />
      )}
      {tab === 'saved' && (
        <SavedScreen settings={settings} onCardOpen={onCardOpen} onNavigateClick={onNavigateClick} />
      )}
      {tab === 'my' && (
        <MyScreen
          lang={settings.lang}
          user={user}
          onOpenSettings={openSettings}
          onLogout={onLogout}
          onDeleteAccount={onDeleteAccount}
        />
      )}

      {showRecommendation && (
        <RecommendationResultScreen
          lang={settings.lang}
          situation={currentSituation}
          places={recommendedPlaces}
          loading={recommendLoading}
          error={recommendError}
          fallback={recommendFallback}
          onBack={closeRecommendation}
          onCardOpen={onCardOpen}
          onNavigateClick={onNavigateClick}
          startedAt={recommendStartedAt}
        />
      )}
      <TabBar current={tab} onChange={goTab} lang={settings.lang} />
    </>
  )
}
