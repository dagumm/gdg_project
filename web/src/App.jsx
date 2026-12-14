// 앱 뼈대 (12/14): 온보딩·설정 → 하단 탭(저장 · 홈 · 마이)으로 화면 전환.
// 화면은 screens/ 아래 파일 하나씩. 지금 탭은 주소 #/home, #/saved, #/my에 맞춰 둬서
// 휴대폰 뒤로 가기와 새로고침에도 같은 탭이 열린다.
import { useEffect, useState } from 'react'
import Onboarding from './components/Onboarding.jsx'
import TabBar from './components/TabBar.jsx'
import HomeScreen from './screens/HomeScreen.jsx'
import SavedScreen from './screens/SavedScreen.jsx'
import MyScreen from './screens/MyScreen.jsx'
import { DEFAULT_SETTINGS, readSettings, writeSettings } from './lib/settings.js'

const TAB_IDS = ['saved', 'home', 'my']

function tabFromHash() {
  const id = window.location.hash.replace(/^#\/?/, '')
  return TAB_IDS.includes(id) ? id : 'home'
}

export default function App() {
  const [settings, setSettings] = useState(() => readSettings() || DEFAULT_SETTINGS)
  const [showSettings, setShowSettings] = useState(() => !readSettings())
  const [tab, setTab] = useState(tabFromHash)

  useEffect(() => {
    const onHash = () => setTab(tabFromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  function goTab(id) {
    window.location.hash = `/${id}`
    window.scrollTo(0, 0)
  }

  function saveSettings(newSettings) {
    setSettings(writeSettings(newSettings))
    setShowSettings(false)
  }

  // 처음 들어왔거나 설정을 바꾸는 중이면 온보딩 화면만 보여 준다(그동안 장소 API는 부르지 않는다)
  if (showSettings) {
    return <Onboarding initialSettings={settings} onSave={saveSettings} />
  }

  const openSettings = () => setShowSettings(true)

  return (
    <>
      {tab === 'home' && <HomeScreen settings={settings} onOpenSettings={openSettings} />}
      {tab === 'saved' && <SavedScreen lang={settings.lang} />}
      {tab === 'my' && <MyScreen lang={settings.lang} onOpenSettings={openSettings} />}
      <TabBar current={tab} onChange={goTab} lang={settings.lang} />
    </>
  )
}
