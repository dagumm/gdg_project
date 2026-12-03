import { useEffect, useRef } from 'react'
import data from './mock/nearby_anam_wed1400.json'

export default function App() {
  const mapRef = useRef(null)
  useEffect(() => {
    window.kakao.maps.load(() => {
      const { kakao } = window
      const map = new kakao.maps.Map(mapRef.current, {
        center: new kakao.maps.LatLng(37.5863, 127.0292), // 안암역
        level: 4,
      })
      data.places.forEach((p) => {
        new kakao.maps.Marker({ map, position: new kakao.maps.LatLng(p.lat, p.lon), title: p.name })
      })
    })
  }, [])
  return <div ref={mapRef} style={{ width: '100%', height: '60vh' }} />
}
