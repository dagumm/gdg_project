// 스플래시 (와이어프레임 Splash): 앱을 열 때 로그인 상태를 확인하는 동안 로고만 보여 준다.
import Logo from '../components/Logo.jsx'

export default function SplashScreen() {
  return (
    <div style={{ minHeight: '100svh', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
      <Logo />
    </div>
  )
}
