import { useMemo } from 'react'

export function Space() {
  const stars = useMemo(() => {
    // Stable positions prevent twinkling on input renders.
    let seed = 81
    const random = () => (seed = seed * 16807 % 2147483647) / 2147483647
    return Array.from({ length: 185 }, (_, index) => ({
      x: random() * 1440, y: random() * 390, r: 0.4 + random() ** 3 * 1.25,
      opacity: 0.22 + random() * 0.7, sparkle: index % 18 === 0,
    }))
  }, [])
  return (
    <div className="space" aria-hidden="true">
      <svg viewBox="0 0 1440 390" preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id="comet" x1="0" y1="1" x2="1" y2="0">
            <stop stopColor="#d6c6ff"/><stop offset="1" stopColor="#a57fff" stopOpacity="0"/>
          </linearGradient>
        </defs>
        {stars.map((s, i) => <circle key={i} cx={s.x} cy={s.y} r={s.r} opacity={s.opacity} fill="#d1c4ff"/>)}
        <g fill="none" stroke="#ab8cff" strokeWidth=".9" strokeDasharray="4 7" opacity=".5">
          <path d="M-60 302Q240 376 378 78T60 170"/>
          <path d="M1020 335Q1435 293 1470 25"/>
        </g>
        <path d="M52 104L207 26M342 258l83-42m633-134 128-64m137 272 147-74" stroke="url(#comet)" strokeWidth="2"/>
        {[[85,222,8],[320,108,6],[388,296,10],[1125,129,8],[1376,90,9],[1307,306,5],[1020,48,5],[479,78,4]].map(([x,y,r],i) =>
          <path className="twinkle" style={{ animationDelay: -i*0.49+'s' }} key={x}
            transform={'translate('+x+' '+y+') scale('+r/10+')'}
            d="M0-12Q1-1 10 0Q1 1 0 12Q-1 1-10 0Q-1-1 0-12" fill="#dfd1ff"/>)}
      </svg>
      <img className="planet" src="/planet.svg" alt="" />
      <img className="explorer" src="/explorer.svg" alt="" />
    </div>
  )
}
