// 앱 뼈대: 스플래시 → 로그인 → (새 사용자면) 온보딩 → 하단 탭(저장 · 홈 · 마이).
// 화면은 screens/ 아래 파일 하나씩. 지금 탭은 주소 #/home, #/saved, #/my에 맞춰 둬서
// 휴대폰 뒤로 가기와 새로고침에도 같은 탭이 열린다.
import { useEffect, useState } from 'react'
import Onboarding from './components/Onboarding.jsx'
import TabBar from './components/TabBar.jsx'
import SplashScreen from './screens/SplashScreen.jsx'
import AuthScreen from './screens/AuthScreen.jsx'
import HomeScreen from './screens/HomeScreen.jsx'
import SavedScreen from './screens/SavedScreen.jsx'
import MyScreen from './screens/MyScreen.jsx'
import {
  DEFAULT_SETTINGS,
  readSettings,
  writeSettings,
  rememberRecommended,
} from './lib/settings.js'
import { errorText, getToken } from './lib/api.js'
import { deleteAccount, fetchMe, finishKakaoLogin, logout, updateMe } from './lib/auth.js'

const TAB_IDS = ['saved', 'home', 'my']
const SERVER_PREFS = ['indoor', 'quiet', 'backrest', 'long_stay'] // 서버가 아는 선호 조건
const SPLASH_MIN_MS = 700

function tabFromHash() {
  const id = window.location.hash.replace(/^#\/?/, '')
  return TAB_IDS.includes(id) ? id : 'home'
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

  const [recommendedPlaces, setRecommendedPlaces] = useState([])
  const [recommendLoading, setRecommendLoading] = useState(false)
  const [recommendError, setRecommendError] = useState('')
  const [currentSituation, setCurrentSituation] = useState(null)

  useEffect(() => {
    const onHash = () => setTab(tabFromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  useEffect(() => {
    let alive = true
    const started = Date.now()

    boot().then(async (result) => {
      await new Promise((r) =>
        setTimeout(r, Math.max(0, SPLASH_MIN_MS - (Date.now() - started))),
      )

      if (!alive) return

      if (result.auth) onAuthDone(result.auth)
      else setUser(result.user)

      if (result.error) setAuthError(result.error)

      setBooting(false)
    })

    return () => {
      alive = false
    }
  }, []) // 앱을 열 때 한 번만

  // 로그인·가입 성공: 새 사용자는 온보딩, 기존 사용자는 서버에 저장된 언어·선호 조건을 이어서 쓴다
  function onAuthDone({ user: me, isNew }) {
    setUser(me)
    setAuthError(null)

    if (isNew) {
      setShowSettings(true)
      return
    }

    const local = readSettings()

    setSettings(
      writeSettings({
        lang: me.lang || local?.lang || 'ko',
        prefs: me.prefs ?? local?.prefs ?? [],
        location: local?.location,
      }),
    )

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

  async function onSituation(situation) {
    setCurrentSituation(situation)
    setRecommendLoading(true)
    setRecommendError('')

    try {
      const res = await fetch('/v1/recommend', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}),
        },
        body: JSON.stringify({
          situation,
          lang: settings.lang,
          prefs: settings.prefs,
          location: settings.location,
        }),
      })

      if (!res.ok) {
        throw new Error(`추천 요청 실패: ${res.status}`)
      }

      const data = await res.json()
      const places = data.places ?? data.items ?? data.results ?? []

      setRecommendedPlaces(places)
      rememberRecommended(situation, places)
    } catch (err) {
      setRecommendedPlaces([])
      setRecommendError(errorText(err, settings.lang))
    } finally {
      setRecommendLoading(false)
    }
  }

  const openSettings = () => setShowSettings(true)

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

  return (
    <>
      {tab === 'home' && (
        <HomeScreen
          settings={settings}
          onOpenSettings={openSettings}
          onSituation={onSituation}
          recommendedPlaces={recommendedPlaces}
          recommendLoading={recommendLoading}
          recommendError={recommendError}
          currentSituation={currentSituation}
        />
      )}

      {tab === 'saved' && <SavedScreen settings={settings} />}

      {tab === 'my' && (
        <MyScreen
          lang={settings.lang}
          user={user}
          onOpenSettings={openSettings}
          onLogout={onLogout}
          onDeleteAccount={onDeleteAccount}
        />
      )}

      <TabBar current={tab} onChange={goTab} lang={settings.lang} />
    </>
  )
}


