import { useEffect, useRef } from 'react'

const highlights = [
  { field: 'Design', x: 98, y: 85, labelX: 4, labelY: 48 },
  { field: 'AI & ML', x: 279, y: 70, labelX: 347, labelY: 33 },
  { field: 'Games', x: 310, y: 179, labelX: 370, labelY: 201 },
]

export function TopicRadar({ fields, select }: {
  fields: Record<string, number>, select: (field: string) => void
}) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const ctx = ref.current?.getContext('2d')
    if (!ctx) return
    ctx.setTransform(2, 0, 0, 2, 0, 0)
    ctx.clearRect(0, 0, 480, 262)
    ctx.strokeStyle = '#489c8950'
    ctx.lineWidth = .75
    const line = (x: number, y: number, endX: number, endY: number) => {
      ctx.beginPath()
      ctx.moveTo(x, y)
      ctx.lineTo(endX, endY)
      ctx.stroke()
    }
    const cx = 207, cy = 131
    for (const radius of [28, 54, 80, 106, 123]) {
      ctx.beginPath()
      ctx.arc(cx, cy, radius, 0, Math.PI * 2)
      ctx.stroke()
    }
    for (let i = 0; i < 180; i++) {
      const a = i * Math.PI / 90
      const edge = i % 5 === 0 ? 129 : 126
      const start = i % 15 === 0 ? 0 : 123
      line(cx + Math.cos(a)*start, cy + Math.sin(a)*start, cx + Math.cos(a)*edge, cy + Math.sin(a)*edge)
    }
    // Each sector represents a topic. Its share of the sampled dots follows its share of the index.
    let seed = 37
    function random() {
      seed = (seed * 16807) % 2147483647
      return seed / 2147483647
    }
    const counts = Object.values(fields)
    const total = counts.reduce((sum, n) => sum + n, 0)
    let angle = -Math.PI / 3
    for (const count of counts) {
      const span = count / total * Math.PI * 2
      const radius = 40 + random() * 60
      for (let n = 0; n < Math.round(3400 * count / total); n++) {
        const a = angle + random() * span
        const distance = Math.min(120, Math.abs(radius + (random() + random() - 1) * 64))
        const size = random() < .05 ? 1.8 : 1
        ctx.fillStyle = 'rgba(88, 205, 174, ' + (.15 + random() * .58) + ')'
        ctx.fillRect(cx + Math.cos(a)*distance, cy + Math.sin(a)*distance, size, size)
      }
      angle += span
    }
    ctx.strokeStyle = '#5ed0ae'
    line(cx, cy, cx + 61, cy - 106)
    for (const item of highlights) {
      if (!fields[item.field]) continue
      const left = item.labelX < cx
      const end = left ? item.labelX + 54 : item.labelX
      line(item.x, item.y, end, item.labelY + 14)
      ctx.fillStyle = '#60eab9'
      ctx.beginPath()
      ctx.arc(item.x, item.y, 3.5, 0, Math.PI*2)
      ctx.fill()
      ctx.beginPath()
      ctx.arc(item.x, item.y, 7.5, 0, Math.PI*2)
      ctx.stroke()
    }
  }, [fields])

  return <div className="radar" aria-label="Featured topics">
    <canvas width="960" height="524" ref={ref} aria-hidden="true"/>
    {highlights.filter(({ field }) => fields[field]).map(({ field, labelX, labelY }) =>
      <button key={field} onClick={() => select(field)}
        style={{ left: labelX/4.8 + '%', top: labelY/2.62 + '%' }}>
        {field}<span>{fields[field].toLocaleString()}</span>
      </button>)}
  </div>
}
