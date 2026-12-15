import { wrap, type Line, type Edition, type Pen } from './text.ts'
import { shapes } from './marks.ts'
import type { Reader, Fold } from './connection.ts'

export const colors = ['#c34527', '#317568', '#4368ab', '#98557c', '#966c16', '#7655b6']
export const colorOf = (index: number) => colors[index] || colors[0]
type Drawable = CanvasRenderingContext2D & {
  drawElementImage: (el: HTMLElement, x: number, y: number) => void
}

export function surface(onResize: () => void) {
  const box = document.querySelector<HTMLElement>('#surface')!
  const page = document.querySelector<HTMLCanvasElement>('#page')!
  const lines = document.querySelector<HTMLElement>('#lines')!
  const layer = document.querySelector<HTMLCanvasElement>('#cursors')!
  const ink = page.getContext('2d') as Drawable
  const marks = layer.getContext('2d')!
  const html = typeof ink.drawElementImage === 'function' && 'requestPaint' in page
  if (html) {
    page.addEventListener('paint', () => {
      ink.clearRect(0, 0, page.width, page.height)
      ink.drawElementImage(lines, 0, 0)
    })
  } else {
    lines.removeAttribute('drawable')
    page.replaceWith(lines)
  }
  let rows: Line[] = [],
    visible: Line[] = []
  let chapter = -1,
    cols = 0,
    cell = 0,
    height = 0,
    count = 0,
    width = 0,
    font = 0
  let source: Edition | undefined
  function resize() {
    width = box.clientWidth
    if (!width) return
    const style = getComputedStyle(lines)
    height = parseFloat(style.lineHeight)
    font = parseFloat(style.fontSize)
    marks.font = style.fontSize + ' ' + style.fontFamily
    cell = marks.measureText('M').width
    cols = Math.max(8, Math.floor((width - 26) / cell))
    count = Math.max(1, Math.floor(box.clientHeight / height))
    for (const canvas of [page, layer]) {
      canvas.width = Math.round(width * devicePixelRatio)
      canvas.height = Math.round(box.clientHeight * devicePixelRatio)
    }
    marks.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0)
    chapter = -1
    onResize()
  }
  new ResizeObserver(resize).observe(box)
  document.fonts.ready.then(resize)
  document.fonts.addEventListener('loadingdone', resize)
  window.addEventListener('resize', resize)
  function show(ed: Edition, index: number, pen: Pen) {
    if (!cols) return
    if (ed !== source || index !== chapter) {
      rows = wrap(ed.text, ed.starts[index], ed.starts[index + 1] ?? ed.text.length, cols)
      chapter = index
      source = ed
    }
    const current = rows.findLastIndex((row) => row.start <= pen.offset)
    const first = Math.max(0, current - Math.min(2, Math.floor(count / 3)))
    visible = rows.slice(first, first + count)
    // Keep unchanged lines and their text nodes intact while typing.
    visible.forEach(({ start, end }, i) => {
      const row = (lines.children[i] as HTMLElement) || lines.appendChild(document.createElement('div'))
      const stop = Math.max(start, Math.min(end, pen.offset))
      const key = start + '-' + end + '-' + stop
      if (row.dataset.line === key && row.dataset.source === ed.text.slice(start, end)) return
      row.dataset.line = key
      row.dataset.source = ed.text.slice(start, end)
      const content = row.dataset.source.replace('\n', '↵')
      const done = document.createElement('span')
      let from = start
      for (const pos of pen.mistakes) {
        if (pos < start || pos >= stop) continue
        const bad = document.createElement('u')
        bad.textContent = ed.text[pos]
        done.append(ed.text.slice(from, pos), bad)
        from = pos + 1
      }
      done.append(content.slice(from - start, stop - start))
      row.replaceChildren(done, content.slice(stop - start))
    })
    while (lines.children.length > visible.length) lines.lastElementChild!.remove()
  }
  function draw(offset: number, peers: Reader[], mainColor: string, folds: Fold[]) {
    marks.clearRect(0, 0, layer.width, layer.height)
    if (!visible.length) return
    const locate = (pos: number) => {
      const i = visible.findIndex((r) => r.start <= pos && r.end > pos)
      if (i < 0) return
      return { x: (pos - visible[i].start) * cell, y: i * height + (height - font) / 2 }
    }
    const inked = new Set<number>()
    for (const fold of folds) {
      const spot = locate(fold.offset)
      if (!spot || inked.has(spot.y)) continue
      inked.add(spot.y)
      marks.save()
      marks.translate(width - 24, spot.y)
      marks.scale(0.24, 0.24)
      marks.strokeStyle = '#d05131'
      marks.lineWidth = 6
      marks.lineJoin = 'round'
      marks.stroke(new Path2D((shapes[fold.mark] || shapes[0]).path))
      marks.restore()
    }
    const local = locate(offset)
    if (local) {
      marks.fillStyle = mainColor
      marks.fillRect(local.x, local.y - 2, 2.5, font + 5)
      marks.globalAlpha = 0.105
      marks.fillRect(local.x, local.y - 2, cell, font + 5)
      marks.globalAlpha = 1
    }
    // A small pennant in the leading, so a nearby reader never covers a word.
    const taken = new Set<number>()
    for (const peer of peers) {
      const spot = locate(peer.offset)
      if (!spot || taken.has(peer.offset)) continue
      taken.add(peer.offset)
      const { x, y } = spot
      marks.fillStyle = colorOf(peer.color)
      marks.fillRect(x + 3, y, 2, font + 3)
      marks.beginPath()
      marks.moveTo(x + 3, y + 1)
      marks.lineTo(x + 3, y - 6)
      marks.lineTo(Math.min(width, x + 12), y - 6)
      marks.fill()
    }
  }
  return { show, draw }
}
