// 상세 화면 (와이어프레임 Home 4 반영 예정, 다검 담당).
// 12/15: HomeScreen.jsx에서 그대로 떼어 냄(동작 변경 없음). 장소를 받아 상세 API를 부르고 보여 준다.
import { useEffect, useState } from 'react'
import { hoursInfo } from '../lib/hours.js'
import { API_BASE_URL, errorText } from '../lib/api.js'
import { isSaved, setSaved } from '../lib/saved.js'
import EditScreen from './EditScreen.jsx'

// 상세 정보에서 필드값 가져오기
function getDetailValue(data, keys) {
  for (const key of keys) {
    if (
      data?.[key] !== undefined &&
      data?.[key] !== null &&
      data[key] !== ''
    ) {
      const value = data[key]

      if (Array.isArray(value)) return value.join(', ')
      if (typeof value === 'object') return JSON.stringify(value)

      return String(value)
    }
  }

  return '정보 없음'
}

// API의 access 값을 이용 대상 문구로 바꾼다
function accessText(access, isEnglish) {
  if (access === 'anyone') return isEnglish ? 'Anyone' : '누구나'
  if (access === 'check') return isEnglish ? 'Check before visiting' : '확인 필요'
  return isEnglish ? 'No information' : '정보 없음'
}

// 카카오맵 길찾기: 카카오맵(앱 또는 웹)을 열어 이 장소까지 길 안내
function openKakaoMap(place) {
  const url = `https://map.kakao.com/link/to/${encodeURIComponent(
    place.name
  )},${place.lat},${place.lon}`

  window.open(url, '_blank', 'noopener,noreferrer')
}

export default function DetailScreen({ place, lang = 'ko', onBack }) {
  const isEnglish = lang === 'en'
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
        if (alive) {
          setDetailError(
            isEnglish
              ? 'Failed to load details.'
              : '상세 정보를 불러오지 못했습니다.'
          )
        }
      } finally {
        if (alive) setDetailLoading(false)
      }
    }

    load()
    return () => { alive = false }
  }, [place.id, isEnglish])

  // 저장 버튼 (와이어프레임 Home 4 오른쪽 위 책갈피)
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

  const detailData = detail?.place ?? detail

  // 잘못된 정보 수정하기 (와이어프레임 Detail 2)
  const [editing, setEditing] = useState(false)
  if (editing && detailData) {
    return (
      <EditScreen place={place} detail={detailData} lang={lang} onClose={() => setEditing(false)} />
    )
  }

  return (
    <section style={{
      padding: '20px',
      border: '1px solid #ddd',
      marginTop: '20px',
    }}>
      <button onClick={onBack}>
        {isEnglish ? 'Back' : '뒤로 가기'}
      </button>

      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <h2 style={{ flex: 1 }}>{isEnglish ? place.name_en || place.name : place.name}</h2>
        <button
          type="button"
          onClick={toggleSave}
          disabled={saved === null || saveBusy}
          aria-pressed={Boolean(saved)}
          aria-label={saved
            ? (isEnglish ? 'Remove from saved' : '저장 취소')
            : (isEnglish ? 'Save' : '저장')}
          style={{ border: 0, background: 'none', padding: 4, lineHeight: 0 }}
        >
          <svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true">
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
      {saveError && <p role="alert">{saveError}</p>}
      <button onClick={() => openKakaoMap(place)}>
        {isEnglish ? 'Directions' : '길찾기'}
      </button>

      {detailLoading && (
        <p>
          {isEnglish
            ? 'Loading details...'
            : '상세 정보를 불러오는 중...'}
        </p>
      )}

      {detailError && <p>{detailError}</p>}

      {detailData && !detailLoading && (
        <div>
          <p>
            <strong>{isEnglish ? 'Operating Hours' : '운영시간'}</strong><br />
            {/* 요일별 시간(hours)을 묶어 보여 주고, 휴관·추정 여부·원문을 아래에 덧붙인다 */}
            {hoursInfo(detailData, isEnglish).lines.map((line) => (
              <span key={line}>{line}<br /></span>
            ))}
            {hoursInfo(detailData, isEnglish).notes.map((note) => (
              <small key={note}>{note}<br /></small>
            ))}
          </p>

          <p>
            <strong>{isEnglish ? 'Address' : '주소'}</strong><br />
            {/* 영어 화면: 공식 영문 주소 + 아래에 한국어 주소(택시·길 묻기용). 영문 주소가 없으면 한국어만 */}
            {isEnglish && detailData.address_en ? (
              <>
                {detailData.address_en}<br />
                <small>{detailData.address}</small>
              </>
            ) : (
              getDetailValue(detailData, ['address'])
            )}
          </p>

          <p>
            <strong>{isEnglish ? 'Eligible Users' : '이용 대상'}</strong><br />
            {accessText(detailData.access, isEnglish)}
          </p>

          <p>
            <strong>{isEnglish ? 'Source' : '출처'}</strong><br />
            {(isEnglish && detailData.source_info?.name_en) || detailData.source_info?.name || getDetailValue(detailData, ['source'])}
          </p>

          <button type="button" onClick={() => setEditing(true)}>
            {isEnglish ? 'Report wrong information' : '잘못된 정보 수정하기'}
          </button>
        </div>
      )}
    </section>
  )
}
