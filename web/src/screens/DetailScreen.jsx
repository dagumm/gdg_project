// 상세 화면 (와이어프레임 Detail 1, 다검 담당).
// 화면 전체를 덮는 한 장: 종류 · 이름 · 저장 → 작은 지도(실내/실외 · 확인 필요) →
// 운영시간 · 편의 요소 · 출처 · 주소 · 이용 대상 → 내부 사진 4칸(더보기, 사진이 있을 때만) → 한 줄 코멘트 →
// 카카오맵으로 길찾기 · 잘못된 정보 수정하기.
// 사진·코멘트는 검토가 끝난(승인된) 정보 수정 제안에서 온다(상세 API의 photos, comments).
import { useEffect, useRef, useState } from 'react'
import { hoursInfo } from '../lib/hours.js'
import { API_BASE_URL, errorText } from '../lib/api.js'
import { isSaved, setSaved } from '../lib/saved.js'
import EditScreen from './EditScreen.jsx'
import './DetailScreen.css'

// 사진 주소(/v1/photos/..)는 서버 기준이라 API 주소의 앞부분을 붙인다
const API_ORIGIN = API_BASE_URL.replace(/\/v1$/, '')

const CATEGORY = {
  library: { ko: '도서관', en: 'Library' },
  public_office: { ko: '공공기관', en: 'Public office' },
  welfare: { ko: '복지시설', en: 'Welfare center' },
  climate_shelter: { ko: '쉼터', en: 'Shelter' },
  youth_center: { ko: '청년센터', en: 'Youth center' },
  bench: { ko: '벤치', en: 'Bench' },
  picnic_table: { ko: '피크닉 테이블', en: 'Picnic table' },
  gazebo: { ko: '정자', en: 'Gazebo' },
}

const AMENITY = {
  backrest: { ko: '등받이', en: 'Backrest' },
  outlet: { ko: '콘센트', en: 'Outlets' },
  wifi: { ko: '와이파이', en: 'Wi-Fi' },
  restroom: { ko: '화장실', en: 'Restroom' },
  water: { ko: '정수기', en: 'Water' },
  heating: { ko: '난방', en: 'Heating' },
}

const TEXT = {
  ko: {
    back: '뒤로 가기',
    save: '저장',
    unsave: '저장 취소',
    indoor: '실내',
    outdoor: '실외',
    check: '확인 필요',
    hours: '운영시간',
    amenities: '편의 요소',
    source: '출처',
    address: '주소',
    access: '이용 대상',
    anyone: '누구나',
    accessCheck: '방문 전 확인 필요',
    photos: '내부 사진',
    more: '더보기',
    less: '접기',
    comments: '한 줄 코멘트',
    none: '정보 없음',
    directions: '카카오맵으로 길찾기',
    edit: '잘못된 정보 수정하기',
    loading: '상세 정보를 불러오는 중…',
    failed: '상세 정보를 불러오지 못했어요.',
  },
  en: {
    back: 'Back',
    save: 'Save',
    unsave: 'Remove from saved',
    indoor: 'Indoor',
    outdoor: 'Outdoor',
    check: 'Check first',
    hours: 'Hours',
    amenities: 'Amenities',
    source: 'Source',
    address: 'Address',
    access: 'Who can use',
    anyone: 'Anyone',
    accessCheck: 'Check before visiting',
    photos: 'Inside photos',
    more: 'More',
    less: 'Less',
    comments: 'Comments',
    none: 'No information',
    directions: 'Directions on Kakao Map',
    edit: 'Report wrong information',
    loading: 'Loading details…',
    failed: 'Failed to load details.',
  },
}

// 카카오맵 길찾기: 카카오맵(앱 또는 웹)을 열어 이 장소까지 길 안내
function openKakaoMap(place, onNavigateClick) {
  onNavigateClick?.(place)
  const url = `https://map.kakao.com/link/to/${encodeURIComponent(
    place.name
  )},${place.lat},${place.lon}`

  window.open(url, '_blank', 'noopener,noreferrer')
}

// 작은 지도: 장소 한 곳에 마커. 움직이지 않는 그림처럼 쓴다
function MiniMap({ lat, lon }) {
  const box = useRef(null)

  useEffect(() => {
    const kakao = window.kakao
    if (!kakao?.maps || !box.current) return
    kakao.maps.load(() => {
      if (!box.current) return
      const center = new kakao.maps.LatLng(lat, lon)
      const map = new kakao.maps.Map(box.current, { center, level: 3, draggable: false })
      map.setZoomable(false)
      new kakao.maps.Marker({ map, position: center })
    })
  }, [lat, lon])

  return <div ref={box} className="detail-map-canvas" />
}

export default function DetailScreen({ place, lang = 'ko', onBack, onNavigateClick }) {
  const isEnglish = lang === 'en'
  const t = TEXT[isEnglish ? 'en' : 'ko']
  const [detail, setDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(true)
  const [detailError, setDetailError] = useState('')

  // 장소가 바뀔 때마다 상세 API 호출
  useEffect(() => {
    let alive = true

    async function load() {
      setDetail(null)
      setDetailError('')
      setDetailLoading(true)

      try {
        const response = await fetch(
          `${API_BASE_URL}/places/${encodeURIComponent(place.id)}`
        )

        if (!response.ok) {
          throw new Error(`상세 API 오류: ${response.status}`)
        }

        const result = await response.json()
        if (alive) setDetail(result.place ?? result)
      } catch (err) {
        console.error('상세 정보 불러오기 실패:', err)
        if (alive) setDetailError(t.failed)
      } finally {
        if (alive) setDetailLoading(false)
      }
    }

    load()
    return () => { alive = false }
  }, [place.id, t.failed])

  // 저장 버튼 (오른쪽 위 책갈피)
  const [saved, setSavedState] = useState(null) // null이면 아직 모름
  const [saveBusy, setSaveBusy] = useState(false)
  const [saveError, setSaveError] = useState('')

  useEffect(() => {
    let alive = true
    isSaved(place.id)
      .then((on) => { if (alive) setSavedState(on) })
      .catch(() => { if (alive) setSavedState(false) })
    return () => { alive = false }
  }, [place.id])

  async function toggleSave() {
    const next = !saved
    setSaveBusy(true)
    setSaveError('')
    try {
      await setSaved(place.id, next)
      setSavedState(next)
    } catch (err) {
      setSaveError(errorText(err, lang))
    } finally {
      setSaveBusy(false)
    }
  }

  // 화면을 열면 맨 위부터 보이게
  const layer = useRef(null)
  useEffect(() => {
    layer.current?.scrollTo(0, 0)
  }, [place.id])

  const [editing, setEditing] = useState(false)
  const [showAllPhotos, setShowAllPhotos] = useState(false)

  const d = detail?.place ?? detail
  const info = d || place
  const name = isEnglish ? info.name_en || info.name : info.name
  const category = CATEGORY[info.category]?.[isEnglish ? 'en' : 'ko']
  const needsCheck =
    info.access === 'check' || info.hours_confidence === 'weekend_unverified'

  if (editing && d) {
    return (
      <div className="detail-layer" ref={layer}>
        <EditScreen place={place} detail={d} lang={lang} onClose={() => setEditing(false)} />
      </div>
    )
  }

  const hours = d ? hoursInfo(d, isEnglish) : null
  const amenities = (d?.amenities || []).map(
    (a) => AMENITY[a]?.[isEnglish ? 'en' : 'ko'] || a
  )
  const source =
    (isEnglish && d?.source_info?.name_en) || d?.source_info?.name || d?.source
  const address = isEnglish && d?.address_en ? d.address_en : d?.address
  const photos = (d?.photos || []).map((p) => `${API_ORIGIN}${p}`)
  const shownPhotos = showAllPhotos ? photos : photos.slice(0, 4)
  const comments = d?.comments || []

  return (
    <div className="detail-layer" ref={layer}>
      <section className="detail">
        <button type="button" className="detail-back" onClick={onBack} aria-label={t.back}>
          ‹
        </button>

        {category && <p className="detail-category">{category}</p>}
        <div className="detail-title">
          <h2>{name}</h2>
          <button
            type="button"
            className="detail-save"
            onClick={toggleSave}
            disabled={saved === null || saveBusy}
            aria-pressed={Boolean(saved)}
            aria-label={saved ? t.unsave : t.save}
          >
            <svg viewBox="0 0 24 24" width="30" height="30" aria-hidden="true">
              <path
                d="M6 3h12a1 1 0 0 1 1 1v17l-7-5-7 5V4a1 1 0 0 1 1-1z"
                fill={saved ? 'var(--color-text)' : 'none'}
                stroke="var(--color-text)"
                strokeWidth="1.8"
                strokeLinejoin="round"
              />
            </svg>
          </button>
        </div>
        {saveError && <p className="detail-error" role="alert">{saveError}</p>}

        {/* 작은 지도 + 실내/실외 · 확인 필요 */}
        <div className="detail-map">
          <MiniMap lat={info.lat} lon={info.lon} />
          <div className="detail-badges">
            <span>{info.indoor ? t.indoor : t.outdoor}</span>
            {needsCheck && <span className="is-check">{t.check}</span>}
          </div>
        </div>

        {detailLoading && <p className="detail-note">{t.loading}</p>}
        {detailError && <p className="detail-error">{detailError}</p>}

        {d && (
          <>
            <dl className="detail-rows">
              <div className="detail-row">
                <dt>{t.hours}</dt>
                <dd>
                  {hours.lines.length
                    ? hours.lines.map((line) => <span key={line}>{line}</span>)
                    : t.none}
                </dd>
              </div>
              {hours.notes.length > 0 && (
                <div className="detail-notes">
                  {hours.notes.map((note) => <small key={note}>{note}</small>)}
                </div>
              )}

              <div className="detail-row">
                <dt>{t.amenities}</dt>
                <dd>{amenities.length ? amenities.join(', ') : t.none}</dd>
              </div>

              <div className="detail-row">
                <dt>{t.source}</dt>
                <dd>{source || t.none}</dd>
              </div>

              <div className="detail-row">
                <dt>{t.address}</dt>
                <dd>
                  {address || t.none}
                  {/* 영어 화면: 택시·길 묻기용으로 한국어 주소도 */}
                  {isEnglish && d.address_en && <small>{d.address}</small>}
                </dd>
              </div>

              <div className="detail-row">
                <dt>{t.access}</dt>
                <dd>{d.access === 'anyone' ? t.anyone : d.access === 'check' ? t.accessCheck : t.none}</dd>
              </div>
            </dl>

            {/* 내부 사진(검토 끝난 것만): 4칸, 더 있으면 더보기. 한 장도 없으면 칸을 그리지 않는다 */}
            {photos.length > 0 && (
              <>
                <div className="detail-section-head">
                  <h3>{t.photos}</h3>
                  {photos.length > 4 && (
                    <button type="button" onClick={() => setShowAllPhotos((v) => !v)}>
                      {showAllPhotos ? t.less : t.more}
                    </button>
                  )}
                </div>
                <div className="detail-photos">
                  {shownPhotos.map((src) => (
                    <a key={src} href={src} target="_blank" rel="noreferrer">
                      <img src={src} alt="" loading="lazy" />
                    </a>
                  ))}
                  {Array.from({ length: Math.max(0, 4 - shownPhotos.length) }, (_, i) => (
                    <span key={`empty-${i}`} className="detail-photo-empty" />
                  ))}
                </div>
              </>
            )}

            {/* 한 줄 코멘트 (검토 끝난 것만) */}
            {comments.length > 0 && (
              <>
                <div className="detail-section-head">
                  <h3>{t.comments}</h3>
                </div>
                <ul className="detail-comments">
                  {comments.map((c) => (
                    <li key={`${c.created_at}-${c.nickname}`}>
                      <p>{c.text}</p>
                      <small>{c.nickname} · {c.created_at.slice(0, 10)}</small>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </>
        )}

        <div className="detail-actions">
          <button type="button" className="detail-primary" onClick={() => openKakaoMap(info, onNavigateClick)}>
            {t.directions}
          </button>
          <button
            type="button"
            className="detail-link"
            onClick={() => setEditing(true)}
            disabled={!d}
          >
            {t.edit}
          </button>
        </div>
      </section>
    </div>
  )
}
