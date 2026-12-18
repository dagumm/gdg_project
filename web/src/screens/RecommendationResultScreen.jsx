// 상황 버튼을 눌렀을 때 표시하는 별도 추천 결과 화면.
import { useState } from 'react'
import PlaceCard from '../components/PlaceCard.jsx'
import DetailScreen from './DetailScreen.jsx'
import './RecommendationResultScreen.css'

const SITUATION_LABELS = {
  quick_sit: { ko: '빠르게 앉기', en: 'Quick seat' },
  study: { ko: '공부', en: 'Study' },
  warm_up: { ko: '따뜻한 공간', en: 'Warm place' },
}

const TEXT = {
  ko: {
    back: '뒤로 가기',
    title: '추천 장소',
    loading: '상황에 맞는 장소를 찾는 중이에요...',
    emptyTitle: '조건에 맞는 장소가 없어요.',
    alternative: (walk) => `도보 ${walk}분까지 범위를 넓혀 주변 장소를 다시 찾아보세요.`,
    noAlternative: '조건을 바꾸거나 주변 장소를 확인해 주세요.',
    fallback: '추천 설명을 불러오지 못해 가까운 장소를 먼저 보여드려요.',
    reason: '추천 이유',
  },
  en: {
    back: 'Back',
    title: 'Recommended places',
    loading: 'Finding places for you...',
    emptyTitle: 'No places match your current filters.',
    alternative: (walk) => `Try expanding your walking distance to ${walk} minutes.`,
    noAlternative: 'Try changing your filters or checking nearby places.',
    fallback: 'We could not load personalized explanations, so nearby matching places are shown first.',
    reason: 'Why this place',
  },
}

export default function RecommendationResultScreen({
  lang = 'ko',
  situation,
  places = [],
  loading = false,
  error = '',
  alternative = null,
  fallback = false,
  onBack,
  onCardOpen,
  onNavigateClick,
}) {
  const isEnglish = lang === 'en'
  const t = TEXT[isEnglish ? 'en' : 'ko']
  const [selectedPlace, setSelectedPlace] = useState(null)
  const situationLabel = SITUATION_LABELS[situation]?.[isEnglish ? 'en' : 'ko']

  function openPlace(place, index) {
    onCardOpen?.(place, index + 1)
    setSelectedPlace(place)
  }

  return (
    <div className="recommend-result-layer">
      <main className="recommend-result">
        <button
          type="button"
          className="recommend-result-back"
          onClick={onBack}
          aria-label={t.back}
        >
          ‹ <span>{t.back}</span>
        </button>

        <header className="recommend-result-heading">
          <p>{situationLabel}</p>
          <h1>{t.title}</h1>
        </header>

        {loading && <p className="recommend-result-message" role="status">{t.loading}</p>}
        {error && <p className="recommend-result-error" role="alert">{error}</p>}

        {!loading && !error && fallback && places.length > 0 && (
          <p className="recommend-result-note">{t.fallback}</p>
        )}

        {!loading && !error && places.length === 0 && (
          <section className="recommend-result-empty">
            <h2>{t.emptyTitle}</h2>
            <p>
              {alternative?.walk_min
                ? t.alternative(alternative.walk_min)
                : t.noAlternative}
            </p>
          </section>
        )}

        {!loading && !error && places.length > 0 && (
          <ol className="recommend-result-list">
            {places.map((place, index) => (
              <li key={place.id}>
                <PlaceCard
                  place={place}
                  lang={lang}
                  onClick={() => openPlace(place, index)}
                />
                {place.reason && (
                  <p className="recommend-result-reason">
                    <strong>{t.reason}</strong>
                    <span>{place.reason}</span>
                  </p>
                )}
              </li>
            ))}
          </ol>
        )}
      </main>

      {selectedPlace && (
        <DetailScreen
          place={selectedPlace}
          lang={lang}
          onBack={() => setSelectedPlace(null)}
          onNavigateClick={onNavigateClick}
        />
      )}
    </div>
  )
}
