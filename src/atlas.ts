import { glyph, shapes } from './marks.ts'
import type { Book, Spot } from './text.ts'
import type { Fold, Reader } from './connection.ts'
import { colorOf } from './surface.ts'

// East and west coasts alternate, leaving space for the names and inscriptions.
const sites: Record<string, [number, number]> = {
  meditations: [18, 24],
  alice: [50, 14],
  frankenstein: [82, 23],
  pride: [17, 74],
  jekyll: [83, 75],
  moby: [50, 83],
}
const brief: Record<string, string> = { alice: 'Wonderland', jekyll: 'Dr Jekyll & Mr Hyde' }
function waves() {
  let seed = 631
  function rand() {
    seed = (seed * 16807) % 2147483647
    return seed / 2147483647
  }
  let strokes = ''
  for (let i = 0; i < 225; i++) {
    const x = Math.floor(rand() * 1200),
      y = Math.floor(rand() * 685)
    if (Math.abs(x - 600) < 205 && Math.abs(y - 342) < 180) continue
    if (Object.values(sites).some(([a, b]) => Math.hypot((a * 12 - x) / 145, (b * 6.85 - y) / 90) < 1))
      continue
    for (let j = 0; j < 1 + rand() * 2; j++) {
      strokes += 'M' + Math.round(x + rand() * 10) + ' ' + (y + 5 * j) + 'q3 2 6 0t6 0t6 0 '
    }
  }
  return `<svg class="sea" viewBox="0 0 1200 685" preserveAspectRatio="none" aria-hidden="true">
  <path class="swells" d="${strokes}"/>
  <path class="voyage" d="M214 135 Q385 28 591 68 T988 148 Q1175 309 995 479 Q805 632 580 574 T205 491 Q52 340 214 135"/>
  </svg>`
}
export function chart(
  books: Book[],
  choose: (spot: Spot, id?: string) => void,
  saved: (id: string) => Spot,
) {
  const map = document.querySelector<HTMLDialogElement>('#atlas')!
  const scroll = map.querySelector<HTMLElement>('.scroll')!
  const islands = map.querySelector<HTMLElement>('.islands')!
  islands.insertAdjacentHTML('afterbegin', waves())
  let selected = 'meditations'
  const compass = map.querySelector<HTMLButtonElement>('.compass')!
  const seats = new Map<string, HTMLElement>()
  const open = (spot: Spot, id?: string) => {
    if (map.matches(':modal')) map.close()
    choose(spot, id)
  }
  let folds: Fold[] = [],
    readers: Reader[] = []
  for (const b of books) {
    const land = document.createElement('article')
    const [left, top] = sites[b.id]
    land.style.left = left + '%'
    land.style.top = top + '%'
    const link = document.createElement('button')
    link.className = 'island'
    link.setAttribute('aria-label', b.title)
    link.dataset.book = b.id
    link.innerHTML = `<img draggable="false" alt="" src="/islands/${b.id}.svg"><h3></h3><span></span>`
    link.querySelector('h3')!.textContent = brief[b.id] || b.title
    link.querySelector('span')!.textContent = b.author
    link.onclick = () => open(saved(b.id))
    const visitors = document.createElement('div')
    visitors.className = 'visitors'
    seats.set(b.id, visitors)
    land.append(link, visitors)
    islands.append(land)
  }
  function populate() {
    for (const [id, seat] of seats) {
      seat.parentElement!.classList.toggle('here', id === selected)
      seat.replaceChildren()
      const people = readers.filter((r) => r.book === id)
      const marks = folds.filter((r) => r.book === id)
      for (const r of people.slice(0, 2)) {
        const watch = document.createElement('button')
        watch.style.setProperty('--pin', colorOf(r.color))
        watch.textContent = r.name
        watch.title = 'Follow ' + r.name
        watch.ariaLabel = watch.title
        watch.onclick = () => open(r, r.id)
        seat.append(watch)
      }
      for (const f of marks.slice(0, 3)) {
        const mark = document.createElement('button')
        mark.append(glyph(f.mark))
        mark.title = f.name + ' · ' + (shapes[f.mark] || shapes[0]).name
        mark.ariaLabel = mark.title
        mark.onclick = () => open(f)
        seat.append(mark)
      }
      if (people.length > 2 || marks.length > 3) {
        const more = document.createElement('button')
        more.textContent = '+' + (Math.max(0, people.length - 2) + Math.max(0, marks.length - 3))
        more.onclick = () => {
          document.querySelector<HTMLButtonElement>('#peers')!.click()
        }
        seat.append(more)
      }
    }
  }
  // A boat in the strait also takes you to the compass's destination.
  const boat = document.createElement('button')
  boat.className = 'boat'
  boat.title = 'Take me to a passage'
  boat.ariaLabel = boat.title
  boat.innerHTML = `<svg viewBox="0 0 74 66" aria-hidden="true">
    <g fill="currentColor">
      <path d="M11 45 Q37 50 66 44 L57 53 Q38 55 19 52Z M37 5L39 49H37Z"/>
      <path fill="var(--rust)" d="M37 5Q30 2 17 10Q25 7 37 11Z"/>
      <path d="M35 10Q31 26 12 41Q21 39 35 44Z M41 13Q48 34 61 41Q54 39 41 44Z"/>
      <path fill="var(--paper)" d="M34 14Q29 28 16 39Q27 36 34 42Z M42 20Q48 34 56 39Q51 38 42 42Z"/>
      <path d="M5 56Q30 54 68 56Q48 57 5 56M16 59Q37 58 51 59Q29 60 16 59M33 62L59 61L46 63Z"/>
    </g></svg>`
  boat.onclick = () => compass.click()
  islands.append(boat)
  let drag: { x: number; y: number; left: number; top: number } | undefined
  let moved = false
  scroll.addEventListener('pointerdown', (e) => {
    moved = false
    if (e.pointerType === 'touch' || e.button !== 0 || (e.target as Element).closest('#welcome')) return
    drag = { x: e.clientX, y: e.clientY, left: scroll.scrollLeft, top: scroll.scrollTop }
  })
  scroll.addEventListener('pointermove', (e) => {
    if (!drag) return
    const x = drag.x - e.clientX,
      y = drag.y - e.clientY
    if (Math.hypot(x, y) > 5) {
      moved = true
      scroll.setPointerCapture(e.pointerId)
    }
    if (moved) scroll.scrollTo(drag.left + x, drag.top + y)
  })
  scroll.addEventListener(
    'click',
    (e) => {
      if (moved && e.detail) e.stopPropagation()
    },
    true,
  )
  for (const end of ['pointerup', 'pointercancel', 'lostpointercapture'])
    scroll.addEventListener(end, () => (drag = undefined))
  compass.onclick = () => {
    const options = folds.filter((f) => seats.has(f.book))
    if (options.length) open(options[Math.floor(Math.random() * options.length)])
    else {
      const other = books.filter((b) => b.id !== selected)
      open(saved(other[Math.floor(Math.random() * other.length)].id))
    }
  }
  function show(id: string) {
    selected = id
    populate()
    map.showModal()
    const [left, top] = sites[id]
    scroll.scrollTo(
      (left * islands.offsetWidth) / 100 - scroll.clientWidth / 2,
      (top * islands.offsetHeight) / 100 - scroll.clientHeight / 2,
    )
  }
  function arrive(id: string) {
    selected = id
    if (!map.open) {
      map.show()
      map.querySelector<HTMLElement>(':focus')?.blur()
    }
    populate()
    scroll.scrollTo(
      (islands.offsetWidth - scroll.clientWidth) / 2,
      (islands.offsetHeight - scroll.clientHeight) / 2,
    )
  }
  return {
    arrive,
    show,
    refresh: (r: Reader[], f: Fold[]) => {
      readers = r
      folds = f
      if (map.open) populate()
    },
  }
}
