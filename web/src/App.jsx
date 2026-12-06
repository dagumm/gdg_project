import { useEffect, useRef } from 'react'
import data from './mock/nearby_anam_wed1400.json'
import PlaceCard from './components/PlaceCard.jsx'

export default function App() {
  const mapBoxRef = useRef(null) // 지도가 들어갈 자리(div)
  const mapRef = useRef(null) // 만들어진 카카오 지도. 카드에서 지도를 움직일 때 쓴다

  useEffect(() => {
    window.kakao.maps.load(() => {
      const { kakao } = window
      const map = new kakao.maps.Map(mapBoxRef.current, {
        center: new kakao.maps.LatLng(37.5863, 127.0292), // 안암역
        level: 4,
      })
      mapRef.current = map
      data.places.forEach((p) => {
        new kakao.maps.Marker({ map, position: new kakao.maps.LatLng(p.lat, p.lon), title: p.name })
      })
    })
  }, [])

  // 카드를 누르면 지도를 그 장소로 옮긴다
  function moveTo(place) {
    if (!mapRef.current) return
    mapRef.current.panTo(new window.kakao.maps.LatLng(place.lat, place.lon))
  }

  return (
    <div>
      <div ref={mapBoxRef} style={{ width: '100%', height: '50vh' }} />

      {/* 카드 목록. API가 이미 가까운 순으로 정렬해서 준다 */}
      <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
        {data.places.map((p) => (
          <li key={p.id}>
            <PlaceCard place={p} onClick={() => moveTo(p)} />
          </li>
        ))}
      </ul>
    </div>
  )
}
