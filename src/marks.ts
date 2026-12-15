export const shapes = [
  {
    name: 'Flame',
    path: 'M51 88 C16 84 9 54 34 29 Q31 47 43 48 C57 34 56 19 47 8 C89 30 94 76 63 86 Q77 65 54 49 Q59 61 47 67 Q42 60 39 59 Q31 77 51 88Z',
  },
  { name: 'Tear', path: 'M48 9 C42 33 18 46 21 65 C26 99 76 97 79 65 C82 43 59 34 48 9Z' },
  { name: 'Star', path: 'M51 8 L59 39 L90 34 L65 54 L85 79 L54 65 L38 94 L39 61 L7 57 L38 45 Z' },
]
const ns = 'http://www.w3.org/2000/svg'
export function glyph(mark: number) {
  const svg = document.createElementNS(ns, 'svg')
  const shape = shapes[mark] || shapes[0]
  svg.setAttribute('viewBox', '0 0 100 100')
  svg.setAttribute('aria-label', shape.name)
  svg.classList.add('glyph')
  const path = document.createElementNS(ns, 'path')
  path.setAttribute('d', shape.path)
  path.setAttribute('pathLength', '1')
  svg.append(path)
  return svg
}

// Keep the gesture local. Only the chosen motif goes into the shared margin.
export function trace(mark: number, finish: () => void) {
  const pad = glyph(mark)
  pad.classList.add('trace')
  const path = pad.querySelector('path')!
  const ink = path.cloneNode() as SVGPathElement
  const hint = document.createElementNS(ns, 'circle')
  hint.setAttribute('r', '4')
  pad.append(ink, hint)
  const length = path.getTotalLength()
  const points = Array.from({ length: 101 }, (_, i) => path.getPointAtLength((i * length) / 100))
  let progress = 0,
    down = false
  const advance = (next: number) => {
    progress = next
    ink.style.strokeDasharray = progress / 100 + ' 1'
    hint.setAttribute('cx', String(points[progress].x))
    hint.setAttribute('cy', String(points[progress].y))
    if (progress === 100) {
      hint.remove()
      down = false
      setTimeout(() => {
        if (pad.isConnected) finish()
      }, 160)
    }
  }
  advance(0)
  const move = (e: PointerEvent) => {
    if (!down || progress >= 100) return
    const box = pad.getBoundingClientRect()
    const x = ((e.clientX - box.left) * 100) / box.width
    const y = ((e.clientY - box.top) * 100) / box.height
    let best = progress,
      dist = 16
    for (let i = progress + 1; i <= Math.min(progress + 14, 100); i++) {
      const d = Math.hypot(points[i].x - x, points[i].y - y)
      if (d < dist) {
        best = i
        dist = d
      }
    }
    if (best > progress) advance(best > 97 ? 100 : best)
  }
  pad.addEventListener('pointerdown', (e) => {
    pad.setPointerCapture(e.pointerId)
    down = true
    move(e)
  })
  pad.addEventListener('pointermove', move)
  pad.addEventListener('lostpointercapture', () => (down = false))
  pad.setAttribute('tabindex', '0')
  pad.setAttribute('role', 'button')
  pad.setAttribute('aria-label', 'Trace ' + shapes[mark].name + ' by holding Space')
  let frame = 0
  pad.addEventListener('keydown', (e) => {
    if (e.key !== ' ') return
    e.preventDefault()
    if (e.repeat || frame) return
    const start = performance.now(),
      at = progress
    const step = (t: number) => {
      if (!pad.isConnected || progress === 100) return
      advance(Math.max(progress, Math.min(100, at + Math.floor((t - start) / 20))))
      frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
  })
  const stop = () => {
    cancelAnimationFrame(frame)
    frame = 0
  }
  pad.addEventListener('keyup', stop)
  pad.addEventListener('blur', stop)
  return pad
}
