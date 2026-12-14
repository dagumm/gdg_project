// 하단 탭: 저장 · 홈 · 마이 (와이어프레임 Home 1, Home 5)
import './TabBar.css'

const TABS = [
  { id: 'saved', ko: '저장', en: 'Saved', icon: BookmarkIcon },
  { id: 'home', ko: '홈', en: 'Home', icon: HomeIcon },
  { id: 'my', ko: '마이', en: 'My', icon: PersonIcon },
]

export default function TabBar({ current, onChange, lang = 'ko' }) {
  return (
    <nav className="tabbar" aria-label={lang === 'en' ? 'Main menu' : '주 메뉴'}>
      {TABS.map(({ id, ko, en, icon: Icon }) => (
        <button
          key={id}
          type="button"
          className={`tabbar-item${current === id ? ' is-active' : ''}`}
          aria-current={current === id ? 'page' : undefined}
          onClick={() => onChange(id)}
        >
          <Icon />
          <span>{lang === 'en' ? en : ko}</span>
        </button>
      ))}
    </nav>
  )
}

function BookmarkIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M6 3h12a1 1 0 0 1 1 1v17l-7-5-7 5V4a1 1 0 0 1 1-1z" />
    </svg>
  )
}

function HomeIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M12 3 2 12h3v9h5v-6h4v6h5v-9h3z" />
    </svg>
  )
}

function PersonIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7z" />
    </svg>
  )
}
