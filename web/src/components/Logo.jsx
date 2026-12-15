// FreeSeat 로고 (디자인 시스템.svg에서 잘라 낸 assets/logo.svg). 스플래시·로그인 화면에서 쓴다.
import logoUrl from '../assets/logo.svg'

export default function Logo({ size = 156 }) {
  return (
    <img
      src={logoUrl}
      alt="FreeSeat"
      width={size}
      height={size}
      style={{ display: 'block', margin: '0 auto' }}
    />
  )
}
