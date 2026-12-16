// 정보 수정하기 (와이어프레임 Detail 2, 다검 담당).
// 운영시간·편의 요소·출처는 연필을 눌러 고치고, 내부 사진(최대 4장)과 한 줄 코멘트(100자)를 덧붙인다.
// "수정 완료"를 누르면 POST /v1/places/{id}/edits로 보낸다. 바로 반영되지 않고 검토 뒤 반영된다.
// 바꾼 항목만 보낸다(안 고친 운영시간·출처·편의 요소는 보내지 않음).
import { useEffect, useRef, useState } from 'react'
import { api, errorText } from '../lib/api.js'
import { hoursInfo } from '../lib/hours.js'
import './EditScreen.css'

const MAX_PHOTOS = 4
const MAX_PHOTO_BYTES = 8 * 1024 * 1024
const COMMENT_MAX = 100
const TEXT_MAX = 100
const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp']

// 서버 AMENITIES와 같은 순서·값
const AMENITIES = [
  { value: 'backrest', ko: '등받이', en: 'Backrest' },
  { value: 'outlet', ko: '콘센트', en: 'Outlets' },
  { value: 'wifi', ko: '와이파이', en: 'Wi-Fi' },
  { value: 'restroom', ko: '화장실', en: 'Restroom' },
  { value: 'water', ko: '정수기', en: 'Water' },
  { value: 'heating', ko: '난방', en: 'Heating' },
]

const TEXT = {
  ko: {
    done: '수정 완료',
    sending: '보내는 중…',
    back: '뒤로 가기',
    hours: '운영시간',
    amenities: '편의 요소',
    source: '출처',
    photos: '내부사진',
    comment: `한 줄 코멘트 (${COMMENT_MAX}자)`,
    commentHint: '예) 오후에는 조용한 공간이네요.',
    hoursHint: '예) 평일 09:00~18:00',
    sourceHint: '예) 기관 홈페이지 공지',
    none: '정보 없음',
    edit: '고치기',
    addPhoto: '사진 추가',
    removePhoto: '사진 빼기',
    nothing: '고친 내용이 없어요. 하나 이상 고치거나 덧붙여 주세요.',
    photoType: 'JPG·PNG·WebP 사진만 올릴 수 있어요.',
    photoSize: '사진 한 장은 8MB까지 올릴 수 있어요.',
    sentTitle: '보내 주셔서 고마워요',
    sentBody: '확인한 뒤 반영할게요. 사진과 코멘트도 확인이 끝나면 상세 화면에 보여요.',
    close: '상세로 돌아가기',
  },
  en: {
    done: 'Submit',
    sending: 'Sending…',
    back: 'Back',
    hours: 'Hours',
    amenities: 'Amenities',
    source: 'Source',
    photos: 'Inside photos',
    comment: `One-line comment (${COMMENT_MAX} chars)`,
    commentHint: 'e.g. Quiet in the afternoon.',
    hoursHint: 'e.g. Weekdays 09:00–18:00',
    sourceHint: 'e.g. Official website notice',
    none: 'No information',
    edit: 'Edit',
    addPhoto: 'Add photo',
    removePhoto: 'Remove photo',
    nothing: 'Nothing changed. Edit or add at least one item.',
    photoType: 'Only JPG, PNG and WebP photos are supported.',
    photoSize: 'Each photo can be up to 8MB.',
    sentTitle: 'Thanks for the update',
    sentBody: 'We will check it before it goes live. Photos and comments show on the detail page after review.',
    close: 'Back to details',
  },
}

function sameSet(a, b) {
  return a.length === b.length && a.every((x) => b.includes(x))
}

// 연필 아이콘 (와이어프레임의 편집 표시)
function Pencil() {
  return (
    <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
      <path d="M4 20l1-4L16 5l3 3L8 19l-4 1z" fill="var(--color-text-sub)" />
    </svg>
  )
}

export default function EditScreen({ place, detail, lang = 'ko', onClose }) {
  const t = TEXT[lang === 'en' ? 'en' : 'ko']
  const isEnglish = lang === 'en'

  // 지금 값 (비교용)
  const currentHours = hoursInfo(detail || {}, isEnglish).lines.join(', ')
  const currentSource =
    (isEnglish && detail?.source_info?.name_en) || detail?.source_info?.name || ''
  const currentAmenities = (detail?.amenities || []).filter((a) =>
    AMENITIES.some((x) => x.value === a)
  )

  const [open, setOpen] = useState({ hours: false, amenities: false, source: false })
  const [hours, setHours] = useState('')
  const [source, setSource] = useState('')
  const [amenities, setAmenities] = useState(currentAmenities)
  const [comment, setComment] = useState('')
  const [photos, setPhotos] = useState([]) // { file, url }
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState(false)
  const fileInput = useRef(null)

  // 미리보기 주소 정리
  const photosRef = useRef(photos)
  useEffect(() => { photosRef.current = photos }, [photos])
  useEffect(() => () => photosRef.current.forEach((p) => URL.revokeObjectURL(p.url)), [])

  function toggleOpen(key) {
    setOpen((o) => ({ ...o, [key]: !o[key] }))
  }

  function toggleAmenity(value) {
    setAmenities((list) =>
      list.includes(value) ? list.filter((v) => v !== value) : [...list, value]
    )
  }

  function addPhotos(fileList) {
    setError('')
    const picked = []
    for (const file of fileList) {
      if (!PHOTO_TYPES.includes(file.type)) {
        setError(t.photoType)
        continue
      }
      if (file.size > MAX_PHOTO_BYTES) {
        setError(t.photoSize)
        continue
      }
      picked.push({ file, url: URL.createObjectURL(file) })
    }
    setPhotos((list) => {
      const room = MAX_PHOTOS - list.length
      picked.slice(room).forEach((p) => URL.revokeObjectURL(p.url))
      return [...list, ...picked.slice(0, room)]
    })
  }

  function removePhoto(index) {
    setPhotos((list) => {
      URL.revokeObjectURL(list[index].url)
      return list.filter((_, i) => i !== index)
    })
  }

  async function submit() {
    const form = new FormData()
    const h = hours.trim()
    const s = source.trim()
    const c = comment.trim()
    if (open.hours && h && h !== currentHours) form.append('hours', h)
    if (open.source && s && s !== currentSource) form.append('source', s)
    if (open.amenities && !sameSet(amenities, currentAmenities)) {
      form.append('amenities', amenities.join(','))
    }
    if (c) form.append('comment', c)
    photos.forEach((p) => form.append('photos', p.file))

    if ([...form.keys()].length === 0) {
      setError(t.nothing)
      return
    }

    setBusy(true)
    setError('')
    try {
      await api(`/places/${encodeURIComponent(place.id)}/edits`, {
        method: 'POST',
        form,
        auth: true,
      })
      setSent(true)
    } catch (err) {
      setError(errorText(err, lang))
    } finally {
      setBusy(false)
    }
  }

  const name = isEnglish ? place.name_en || place.name : place.name

  if (sent) {
    return (
      <section className="edit edit-sent">
        <h2>{t.sentTitle}</h2>
        <p>{t.sentBody}</p>
        <button type="button" className="edit-primary" onClick={onClose}>
          {t.close}
        </button>
      </section>
    )
  }

  const amenityLabel = (v) => AMENITIES.find((a) => a.value === v)?.[isEnglish ? 'en' : 'ko'] || v

  return (
    <section className="edit">
      <header className="edit-head">
        <button type="button" className="edit-back" onClick={onClose} aria-label={t.back}>
          ‹
        </button>
        <h2>{name}</h2>
        <button type="button" className="edit-done" onClick={submit} disabled={busy}>
          {busy ? t.sending : t.done}
        </button>
      </header>

      {/* 운영시간 */}
      <div className="edit-row">
        <span className="edit-label">{t.hours}</span>
        <span className="edit-value">{currentHours || t.none}</span>
        <button type="button" className="edit-pencil" onClick={() => toggleOpen('hours')}
          aria-label={`${t.hours} ${t.edit}`} aria-expanded={open.hours}>
          <Pencil />
        </button>
      </div>
      {open.hours && (
        <input className="edit-input" value={hours} maxLength={TEXT_MAX}
          placeholder={t.hoursHint} onChange={(e) => setHours(e.target.value)} aria-label={t.hours} />
      )}

      {/* 편의 요소 */}
      <div className="edit-row">
        <span className="edit-label">{t.amenities}</span>
        <span className="edit-value">
          {currentAmenities.length ? currentAmenities.map(amenityLabel).join(', ') : t.none}
        </span>
        <button type="button" className="edit-pencil" onClick={() => toggleOpen('amenities')}
          aria-label={`${t.amenities} ${t.edit}`} aria-expanded={open.amenities}>
          <Pencil />
        </button>
      </div>
      {open.amenities && (
        <div className="edit-chips">
          {AMENITIES.map((a) => {
            const on = amenities.includes(a.value)
            return (
              <button key={a.value} type="button" aria-pressed={on}
                className={on ? 'edit-chip on' : 'edit-chip'} onClick={() => toggleAmenity(a.value)}>
                {isEnglish ? a.en : a.ko}
              </button>
            )
          })}
        </div>
      )}

      {/* 출처 */}
      <div className="edit-row">
        <span className="edit-label">{t.source}</span>
        <span className="edit-value">{currentSource || t.none}</span>
        <button type="button" className="edit-pencil" onClick={() => toggleOpen('source')}
          aria-label={`${t.source} ${t.edit}`} aria-expanded={open.source}>
          <Pencil />
        </button>
      </div>
      {open.source && (
        <input className="edit-input" value={source} maxLength={TEXT_MAX}
          placeholder={t.sourceHint} onChange={(e) => setSource(e.target.value)} aria-label={t.source} />
      )}

      {/* 내부 사진 4칸 */}
      <p className="edit-label edit-block">{t.photos}</p>
      <div className="edit-photos">
        {Array.from({ length: MAX_PHOTOS }, (_, i) => {
          const p = photos[i]
          if (p) {
            return (
              <div key={p.url} className="edit-photo">
                <img src={p.url} alt="" />
                <button type="button" className="edit-photo-x" onClick={() => removePhoto(i)}
                  aria-label={t.removePhoto}>×</button>
              </div>
            )
          }
          return (
            <button key={`empty-${i}`} type="button" className="edit-photo edit-photo-add"
              onClick={() => fileInput.current?.click()} aria-label={t.addPhoto}>
              +
            </button>
          )
        })}
      </div>
      <input ref={fileInput} type="file" accept={PHOTO_TYPES.join(',')} multiple hidden
        onChange={(e) => { addPhotos([...e.target.files]); e.target.value = '' }} />

      {/* 한 줄 코멘트 */}
      <p className="edit-label edit-block">{t.comment}</p>
      <textarea className="edit-comment" value={comment} maxLength={COMMENT_MAX}
        placeholder={t.commentHint} onChange={(e) => setComment(e.target.value)} aria-label={t.comment} />
      <p className="edit-count">{comment.length}/{COMMENT_MAX}</p>

      {error && <p className="edit-error" role="alert">{error}</p>}
    </section>
  )
}
