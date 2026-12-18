// 저장 화면 (와이어프레임 Home 5): 저장한 장소 / 추천 장소 탭.
// - 저장한 장소: 서버(GET /v1/me/saved). 기준 위치로 도보 시간을 계산해 받는다
// - 추천 장소: 가장 최근에 받은 AI 추천 결과(이 기기에 저장, lib/saved.js)
// 카드를 누르면 상세 화면이 열리고, 상세에서 저장을 끄고 돌아오면 목록이 새로 고쳐진다.
import { useCallback, useEffect, useState } from 'react'
import PlaceCard from '../components/PlaceCard.jsx'
import DetailScreen from './DetailScreen.jsx'
import { errorText } from '../lib/api.js'
import { baseLocation } from '../lib/location.js'
import { fetchSaved, recentRecommended } from '../lib/saved.js'
import './SavedScreen.css'

const TEXT = {
  ko: {
    saved: '저장한 장소', recommended: '추천 장소', loading: '불러오는 중…', retry: '다시 시도',
    emptySaved: '아직 저장한 장소가 없어요.\n상세 화면에서 저장 버튼을 눌러 보세요.',
    emptyRecommended: '아직 추천받은 장소가 없어요.\n홈에서 상황 버튼을 눌러 보세요.',
  },
  en: {
    saved: 'Saved places', recommended: 'Recommended', loading: 'Loading…', retry: 'Try again',
    emptySaved: 'No saved places yet.\nTap the save button on a place.',
    emptyRecommended: 'No recommendations yet.\nTry a situation button on Home.',
  },
}

export default function SavedScreen({ settings, onCardOpen, onNavigateClick }) {
  const lang = settings?.lang === 'en' ? 'en' : 'ko'
  const t = TEXT[lang]
  const [tab, setTab] = useState('saved')
  const [places, setPlaces] = useState(null) // null이면 불러오는 중
  const [error, setError] = useState('')
  const [selected, setSelected] = useState(null)

  const loadSaved = useCallback(async () => {
    setError('')
    try {
      const where = await baseLocation(settings)
      setPlaces(await fetchSaved(where))
    } catch (err) {
      setError(errorText(err, lang))
      setPlaces([])
    }
  }, [settings, lang])

  useEffect(() => {
    // 처음 열 때 한 번 불러온다(목록이 바뀌면 closeDetail에서 다시 부른다)
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadSaved()
  }, [loadSaved])

  function openPlace(place, index) {
    onCardOpen?.(place, index + 1)
    setSelected(place)
  }

  function closeDetail() {
    setSelected(null)
    loadSaved()
  }

  if (selected) {
    return (
      <div className="screen">
        <DetailScreen place={selected} lang={lang} onBack={closeDetail} onNavigateClick={onNavigateClick} />
      </div>
    )
  }

  const recent = recentRecommended()
  const list = tab === 'saved' ? places : recent?.places || []
  const empty = tab === 'saved' ? t.emptySaved : t.emptyRecommended

  return (
    <div className="screen">
      <div className="saved-tabs" role="tablist">
        {['saved', 'recommended'].map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            className={`saved-tab${tab === id ? ' is-active' : ''}`}
            onClick={() => setTab(id)}
          >
            {t[id]}
          </button>
        ))}
      </div>

      {tab === 'saved' && error && (
        <div className="empty">
          <p role="alert">{error}</p>
          <button type="button" className="saved-retry" onClick={loadSaved}>{t.retry}</button>
        </div>
      )}

      {list === null && <p className="empty">{t.loading}</p>}

      {list && list.length === 0 && !(tab === 'saved' && error) && (
        <p className="empty" style={{ whiteSpace: 'pre-line' }}>{empty}</p>
      )}

      {list && list.length > 0 && (
        <ul className="saved-list">
          {list.map((p, index) => (
            <li key={p.id}>
              <PlaceCard place={p} lang={lang} onClick={() => openPlace(p, index)} />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
