// 로고 자리. 와이어프레임처럼 회색 원 + 글자. 로고 파일(SVG)을 받으면 이 파일만 바꾼다.
export default function Logo({ size = 156 }) {
  return (
    <div
      role="img"
      aria-label="FreeSeat"
      style={{
        width: size,
        height: size,
        borderRadius: '50%',
        background: 'var(--color-unselected)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        fontSize: Math.round(size / 6),
        fontWeight: 700,
        color: 'var(--color-text)',
        margin: '0 auto',
      }}
    >
      FreeSeat
    </div>
  )
}
