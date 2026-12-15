import {
  createElement,
  ArrowRight,
  Compass,
  CircleHelp,
  Dices,
  DoorOpen,
  LockKeyhole,
  Moon,
  Sun,
  Bookmark,
  Keyboard,
  X,
  Link,
  ChevronDown,
  ChevronRight,
  Eye,
  Check,
  UsersRound,
  type IconNode,
} from 'lucide'
import { chart } from './atlas.ts'
import { glyph, shapes, trace } from './marks.ts'
import { connect, commons, closedRoom, type LiveState, type Reader, type Fold } from './connection.ts'
import { load, clip, chapterOf, Pen, type Edition, type Spot, type Book } from './text.ts'
import { surface, colorOf, colors } from './surface.ts'

const $ = <T extends HTMLElement = HTMLElement>(s: string) => document.querySelector<T>(s)!
const icons = {
  DoorOpen,
  ChevronDown,
  ArrowRight,
  Compass,
  CircleHelp,
  Dices,
  Bookmark,
  Keyboard,
  X,
  Link,
}
const icon = (node: IconNode) => createElement(node, { 'aria-hidden': 'true', 'stroke-width': '1.7' })
document
  .querySelectorAll<HTMLElement>('[data-icon]')
  .forEach((el) => el.replaceWith(icon(icons[el.dataset.icon as keyof typeof icons])))
const store = {
  get(key: string) {
    try {
      return localStorage.getItem('dogear.' + key)
    } catch {
      return null
    }
  },
  set(key: string, value: string) {
    try {
      localStorage.setItem('dogear.' + key, value)
    } catch {
      /* private mode */
    }
  },
}
const dialog = $<HTMLDialogElement>('dialog')
const atlas = $<HTMLDialogElement>('#atlas')
const panel = $('#panel')
const input = $<HTMLTextAreaElement>('#typing')
const nameInput = $<HTMLInputElement>('#name')
const toast = $('#toast')
let timer = 0
function notify(text: string) {
  toast.textContent = text
  toast.hidden = false
  clearTimeout(timer)
  timer = window.setTimeout(() => (toast.hidden = true), 2800)
}
function button(label: string, action: () => void, cls = '') {
  const b = document.createElement('button')
  b.type = 'button'
  b.className = cls
  b.textContent = label
  b.onclick = action
  return b
}
function el(tag: string, text: string, cls = '') {
  const node = document.createElement(tag)
  node.className = cls
  node.textContent = text
  return node
}
function theme(toggle = false) {
  const dark = (document.documentElement.dataset.theme === 'night') !== toggle
  const setting = dark ? 'night' : 'paper'
  document.documentElement.dataset.theme = setting
  store.set('theme', setting)
  document
    .querySelectorAll('[data-do=theme]')
    .forEach((b) => b.replaceChildren(icon(dark ? Sun : Moon)))
  document
    .querySelector('meta[name=theme-color]')!
    .setAttribute('content', dark ? '#21221f' : '#f8f6ef')
}
theme()

const books: Book[] = await fetch('/books/catalog.json')
  .then((r) => r.json())
  .catch(() => null)
if (!books?.length) {
  $('#welcome p').textContent = 'The library could not load. Please refresh to try again.'
  $('#admission').hidden = true
  throw new Error('Book catalog unavailable')
}
const book = (id: string) => books.find((b) => b.id === id)
const saved = (id: string) => ({ book: id, offset: Math.max(0, Number(store.get('place.' + id)) || 0) })
const last = saved(book(store.get('last') || '')?.id || 'meditations')
// Invitations live in fragments. A closed-room invitation carries its name only.
const invitation = location.hash.match(/^#join\/(open|closed)\/((?:[a-z0-9-]|%20){1,30})$/)
const link = location.hash.match(/^#([a-z]+)\/(\d+)$/)
let choice = link && book(link[1]) ? { book: link[1], offset: +link[2] } : last
let active = false,
  me = store.get('name') || '',
  myColor = Number(store.get('color')) || 0
nameInput.value = me
let own: Spot = choice,
  current = '',
  ed: Edition,
  pageIndex = -1,
  pen: Pen
let following = '',
  waitingFor = '',
  opening = 0,
  previous: Spot | undefined
let live: LiveState = { id: '', online: false, readers: [], folds: [], rooms: [] }
let roomName = commons,
  closed = false
const display = (s: string) => s.replace(/(^| )\w/g, (c) => c.toUpperCase())
const others = () => live.readers.filter((r) => r.id !== live.id && book(r.book))
const writers = () => others().filter((r) => !r.following)
const seatId = (id: string) => writers().find((r) => r.id === id)
const watched = () => seatId(following)
const mine = () => live.folds.find((f) => f.id === live.id)
const position = () => ({ book: current, offset: pen.offset })
const map = chart(books, choose, saved)
const screen = surface(() => {
  if (active) render()
})
function invite() {
  $('#invitation').replaceChildren(
    document.createTextNode((choice.offset ? 'Resume ' : 'Begin with ') + book(choice.book)!.title),
    icon(ArrowRight),
  )
}
invite()
map.arrive(choice.book)
function focus() {
  if (active && !following && !dialog.open && !atlas.open) input.focus({ preventScroll: true })
}
atlas.addEventListener('close', focus)
dialog.addEventListener('close', () => {
  if (!dialog.open) {
    panel.replaceChildren()
    glimpses.clear()
    focus()
  }
})
dialog.addEventListener('click', (e) => {
  if (e.target === dialog) dialog.close()
})
$('#surface').onclick = focus
function sharePosition() {
  if (!active) return
  connection.move({ ...position(), name: me, color: myColor, following })
}
function save() {
  own = position()
  store.set('last', own.book)
  store.set('place.' + own.book, String(own.offset))
}
function dot(color: number) {
  const d = el('b', '', 'dot')
  d.style.background = colorOf(color)
  return d
}
function status() {
  const peers = others()
  map.refresh(writers(), live.folds)
  document.body.classList.toggle('online', live.online)
  const n = peers.length + (active ? 1 : 0)
  $('#count').textContent = live.online ? String(n) : '–'
  $('#door').textContent = !live.online
    ? 'Connecting to room…'
    : n === 0
      ? 'Room open'
      : n === 1
        ? '1 reader here'
        : n + ' readers here'
  if (!active) {
    const reader = writers()[0]
    $('#door').textContent = reader
      ? reader.name + ' is reading ' + book(reader.book)!.title
      : $('#door').textContent
    return
  }
  const nearby = peers.filter((r) => r.book === current)
  const watching = nearby.filter((r) => r.following === live.id).length
  $('#peers').replaceChildren(
    ...nearby.slice(0, 4).map((r) => dot(r.color)),
    el(
      'span',
      !live.online
        ? 'Reading offline'
        : watching
          ? watching + ' following you'
          : nearby.length
            ? nearby.length + ' more in this book'
            : 'Discover readers',
    ),
    icon(ChevronRight),
  )
  $('#profile').replaceChildren(dot(myColor), el('span', me))
  const f = mine()
  const marked = f?.book === current && f.offset === pen.offset
  const fold = $('[data-do=fold]')
  fold.classList.toggle('marked', marked)
  fold.title = marked ? 'Change my dogear' : 'Leave a dogear'
  fold.setAttribute('aria-label', fold.title)
}
function cursors() {
  if (!active) return
  const peers = writers().filter((r) => r.id !== following && r.book === current)
  if (following && own.book === current)
    peers.push({ ...own, id: live.id, name: me, color: myColor, following: '' })
  screen.draw(
    pen.offset,
    peers,
    colorOf(watched()?.color ?? myColor),
    live.folds.filter((f) => f.book === current),
  )
}
function render() {
  const index = chapterOf(ed, pen.offset)
  if (index !== pageIndex) {
    pageIndex = index
    $('#chapter').replaceChildren(el('span', ed.chapters[index].title), icon(ChevronDown))
  }
  const done = pen.offset === ed.text.length
  const progress = (pen.offset / ed.text.length) * 100
  $('#progress div').style.width = progress + '%'
  $('#position').textContent = (done ? '100' : progress.toFixed(2)) + '% of book'
  const hint = $('#hint')
  if (done) {
    hint.replaceChildren(el('em', 'The end. '), button('Find another book', library))
  } else if (ed.text[pen.offset] === '\n') {
    hint.replaceChildren(
      el('kbd', 'Enter'),
      el('span', ed.starts[index + 1] === pen.offset + 1 ? 'Next chapter' : 'Next paragraph'),
    )
  } else if (!pen.offset) {
    hint.textContent = following ? '' : 'Start typing to read along'
  } else {
    hint.textContent = following
      ? ''
      : ed.starts.length > 1
        ? 'Chapter ' + (index + 1) + ' of ' + ed.starts.length
        : ''
  }
  screen.show(ed, index, pen)
  cursors()
  const mark = mine()
  if (mark?.book === current) {
    const button = $('[data-do=fold]')
    const here = mark.offset === pen.offset
    button.classList.toggle('marked', here)
    button.title = here ? 'Change my dogear' : 'Leave a dogear'
    button.setAttribute('aria-label', button.title)
  }
}

async function go(spot: Spot, follow = '', remember = false) {
  if (!book(spot.book)) return
  const serial = ++opening
  let next: Edition
  try {
    next = await load(spot.book)
  } catch {
    notify('Could not open this book. Try again.')
    return
  }
  if (serial !== opening) return
  const target = follow && writers().find((r) => r.id === follow)
  if (follow && !target) {
    notify('This reader has left.')
    return
  }
  if (target && target.book !== spot.book) return go(target, follow)
  if (remember && active && !following) previous = position()
  if (!active || current !== spot.book || following !== follow) {
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches)
      $('#desk').animate(
        [
          { opacity: 0, translate: '0 10px' },
          { opacity: 1, translate: '0 0' },
        ],
        { duration: 320, easing: 'ease-out' },
      )
  }
  following = follow
  current = spot.book
  ed = next
  pageIndex = -1
  pen = new Pen(next.text, Math.min(next.text.length, target ? target.offset : spot.offset))
  if (!active) atlas.close()
  active = true
  document.body.classList.add('reading')
  const title = book(current)!
  $<HTMLImageElement>('#engraving').src = '/islands/' + current + '.svg'
  document.title = title.title + ' · Dogear'
  $('#title').textContent = title.title
  $('#author').textContent = title.author
  input.disabled = !!follow
  $('#watch').hidden = !follow
  if (target) $('#watch span').replaceChildren(dot(target.color), 'Following ' + target.name)
  else save()
  dialog.close()
  focus()
  status()
  render()
  sharePosition()
}
function choose(spot: Spot, follow = '') {
  if (active) {
    void go(spot, follow, true)
    return
  }
  choice = { book: spot.book, offset: spot.offset }
  waitingFor = follow
  invite()
  if (follow)
    $('#invitation').replaceChildren(
      icon(Eye),
      'Follow ' + writers().find((r) => r.id === follow)?.name,
      icon(ChevronDown),
    )
  dialog.close()
  map.arrive(spot.book)
  if (nameInput.value.trim()) $<HTMLFormElement>('#admission').requestSubmit()
  else nameInput.focus({ preventScroll: true })
}
let rosterKey = '',
  queued = false,
  myMark = ''
let visibleFolds: Fold[] = []
function changed() {
  queued = false
  const key = JSON.stringify([
    live.online,
    live.id,
    live.rooms,
    others().map((r) => [r.id, r.name, r.book, r.color, r.following]),
  ])
  if (key !== rosterKey || visibleFolds !== live.folds) {
    visibleFolds = live.folds
    rosterKey = key
    const newMark = JSON.stringify(mine() || null)
    if (myMark && newMark !== myMark && active && live.online && marking) {
      notify(mine() ? 'Dogear left in the margin' : 'Dogear removed')
      marking = false
    }
    myMark = newMark
    status()
    if (dialog.open && modal === 'room') room()
    if (dialog.open && modal === 'rooms') rooms()
    if (!active && waitingFor && !writers().some((r) => r.id === waitingFor)) {
      waitingFor = ''
      invite()
    }
  }
  if (dialog.open && modal === 'room') updatePassages()
  if (!active) return
  if (following) {
    const target = watched()
    if (!target) {
      notify('Reader left. Back at your place.')
      void go(own)
    } else if (target.book !== current) {
      void go(target, following)
    } else if (target.offset !== pen.offset) {
      pen.offset = Math.min(ed.text.length, target.offset)
      render()
    } else cursors()
  } else cursors()
}
function start() {
  return connect((state) => {
    live = state
    if (!queued) {
      queued = true
      requestAnimationFrame(changed)
    }
  })
}
let connection = start()
window.addEventListener('pagehide', () => connection.close())
window.addEventListener('pageshow', (e) => {
  if (e.persisted) location.reload()
})
$('#admission').onsubmit = (e) => {
  e.preventDefault()
  me = nameInput.value.trim()
  if (!me) return
  if (!store.get('color')) myColor = [...me].reduce((n, c) => n + c.charCodeAt(0), 0) % colors.length
  store.set('name', me)
  store.set('color', String(myColor))
  if (link || invitation) history.replaceState(null, '', location.pathname + location.search)
  if (waitingFor && !writers().some((r) => r.id === waitingFor)) waitingFor = ''
  if (waitingFor) own = last
  void go(choice, waitingFor)
}
let idle = 0
function wake() {
  document.body.classList.remove('absorbed')
}
document.addEventListener('pointermove', wake, { passive: true })
document.addEventListener('pointerdown', wake, { passive: true })
document.addEventListener('focusin', wake)
function write(chars: string, erase = false, word = false) {
  if (!active || following || atlas.open || dialog.open) return
  const before = pen.offset
  if (erase) pen.erase(word)
  else for (const ch of chars) pen.type(ch)
  if (before !== pen.offset) {
    render()
    sharePosition()
    save()
    document.body.classList.add('absorbed')
    clearTimeout(idle)
    idle = window.setTimeout(wake, 2200)
  }
}
// Native input keeps mobile keyboards, dead keys and IME composition working.
input.addEventListener('beforeinput', (e) => {
  if (e.isComposing) return
  if (e.inputType.startsWith('delete')) {
    e.preventDefault()
    write('', true, e.inputType.includes('Word'))
  } else if (e.inputType === 'insertLineBreak') {
    e.preventDefault()
    write('\n')
  }
})
input.oninput = (e) => {
  if ((e as InputEvent).isComposing) return
  write(input.value)
  input.value = ''
}
document.addEventListener('keydown', (e) => {
  if (!active || e.isComposing || atlas.open || dialog.open || following) return
  const mod = e.ctrlKey || e.metaKey
  if (mod && (e.key === 'b' || e.key === 'g' || e.key === 'u')) {
    e.preventDefault()
    if (e.key === 'u')
      void go({ book: current, offset: ed.text.lastIndexOf('\n', pen.offset - 1) + 1 }, '', true)
    else if (e.key === 'b') library()
    else chapters()
  } else if (e.key === 'Escape') {
    if (previous) {
      const spot = previous
      previous = undefined
      void go(spot)
    } else room()
  } else if (e.key === 'Backspace') {
    e.preventDefault()
    write('', true, mod || e.altKey)
  } else if (!mod && !e.altKey && (e.key.length === 1 || e.key === 'Enter')) {
    if (e.target instanceof HTMLButtonElement && (e.key === ' ' || e.key === 'Enter')) return
    if (e.key === 'Enter') {
      e.preventDefault()
      write('\n')
    } else if (e.target !== input) {
      e.preventDefault()
      focus()
      write(e.key)
    }
  }
})

let modal = '',
  marking = false
function show(id: string, title: string) {
  if (active) atlas.close()
  modal = id
  $('#modal-title').textContent = title
  panel.replaceChildren()
  if (!dialog.open) dialog.showModal()
}
function library() {
  dialog.close()
  if (active) map.show(current)
  else if (nameInput.value.trim()) $<HTMLFormElement>('#admission').requestSubmit()
  else nameInput.focus()
}
function chapters() {
  show('chapters', book(current)!.title)
  ed.chapters.forEach((c, i) => {
    const row = button('', () => choose({ book: current, offset: ed.starts[i] }), 'entry chapter')
    row.append(el('h3', c.title), el('small', clip(c.text, 0)))
    if (pageIndex === i) row.append(icon(Check))
    panel.append(row)
  })
  panel.children[pageIndex]?.scrollIntoView({ block: 'center' })
}
// The book is the shared source of truth. Render a live glimpse without
// transmitting typed letters or putting a second cursor on the wire.
const glimpses = new Map<string, { line: HTMLElement; edition: Edition }>()
function updatePassages() {
  for (const reader of writers()) {
    const item = glimpses.get(reader.id)
    if (!item) continue
    const { line, edition } = item
    const pos = Math.min(edition.text.length, reader.offset)
    const start = Math.max(pos - 21, 0)
    const before = el('span', edition.text.slice(start, pos))
    const after = edition.text.slice(pos, pos + 32)
    before.style.borderColor = colorOf(reader.color)
    line.replaceChildren(before, after)
  }
}
function rooms() {
  show('rooms', 'Rooms')
  const actions = el('div', '', 'room-actions')
  actions.append(
    button('New room', () => door(true), 'outline'),
    button('Join closed room', () => door(false), 'outline'),
  )
  const list = el('section', '', 'room-list')
  for (const name of [commons, ...live.rooms]) {
    const row = button('', () => void enterRoom(name, false), 'entry')
    row.append(
      icon(DoorOpen),
      el('h3', display(name)),
      icon(!closed && name === roomName ? Check : ChevronRight),
    )
    list.append(row)
  }
  panel.append(actions, el('h4', 'Open rooms'), list)
  if (closed) panel.append(el('p', 'You’re in ' + display(roomName) + ', a closed room.'))
  if (!live.online) panel.append(el('p', 'Connecting…'))
}
let changing = false
async function enterRoom(name: string, create: boolean, password = '', message?: HTMLElement) {
  if (changing) return
  changing = true
  try {
    if (message) message.textContent = 'Opening…'
    const address = password ? await closedRoom(name, password) : name
    await connection.enter(address, create)
    myMark = ''
    roomName = name
    closed = !!password
    const title = display(name)
    $('#room-name').textContent = name === commons ? 'Rooms' : title
    $('#map-room').textContent = title
    for (const element of document.querySelectorAll<HTMLElement>('[data-do=rooms]')) {
      element.title = closed ? 'Closed room · ' + title : title
      element.querySelector('svg')!.replaceWith(icon(closed ? LockKeyhole : DoorOpen))
    }
    waitingFor = ''
    if (!active) invite()
    if (invitation) history.replaceState(null, '', location.pathname + location.search)
    dialog.close()
    if (following) await go(own)
    else sharePosition()
    notify((closed ? 'Closed room · ' : 'Joined ') + title)
  } catch (e) {
    const reason = e instanceof Error ? e.message : 'Could not enter the room.'
    if (message) message.textContent = reason
    else panel.append(el('p', reason))
  } finally {
    changing = false
  }
}
function door(create: boolean) {
  show('door', create ? 'New room' : 'Join closed room')
  const form = document.createElement('form')
  form.className = 'door'
  const name = document.createElement('input')
  name.placeholder = 'Room name'
  name.setAttribute('aria-label', 'Room name')
  name.required = true
  name.maxLength = 30
  name.className = 'field'
  name.title = 'Use letters, numbers, spaces or hyphens.'
  const pass = document.createElement('input')
  pass.type = 'password'
  pass.autocomplete = create ? 'new-password' : 'current-password'
  pass.placeholder = 'Password'
  pass.setAttribute('aria-label', 'Password')
  pass.className = 'field'
  const choice = el('div', '', 'room-actions')
  const explanation = el('p', '')
  const toggle = (privateRoom: boolean) => {
    pass.hidden = !privateRoom
    pass.required = privateRoom
    if (!privateRoom) pass.value = ''
    explanation.textContent = privateRoom
      ? 'Hidden from the directory. Share the name and password with the people you want here.'
      : 'Anyone can find this room and enter without a password.'
    Array.from(choice.children).forEach((el, i) =>
      el.setAttribute('aria-pressed', String(i === Number(privateRoom))),
    )
  }
  if (create)
    choice.append(
      button('Open', () => toggle(false), 'outline'),
      button('Closed', () => toggle(true), 'outline'),
    )
  toggle(!create)
  const message = el('div', '', 'error')
  message.setAttribute('role', 'status')
  const submit = button(create ? 'Create room' : 'Join room', () => {}, 'primary')
  submit.type = 'submit'
  form.append(choice, explanation, name, pass, message, submit)
  form.onsubmit = (e) => {
    e.preventDefault()
    const label = name.value.trim().toLowerCase().replace(/ +/g, ' ')
    if (!label || !/^[a-z0-9 -]+$/.test(label)) {
      message.textContent = 'Choose a room name with letters, numbers, spaces or hyphens.'
      return
    }
    void enterRoom(label, create, pass.value, message)
  }
  panel.append(form, button('All rooms', rooms, 'remove'))
  name.focus()
}
function acceptInvitation() {
  if (!invitation) return
  const label = decodeURIComponent(invitation[2])
  if (invitation[1] === 'closed') {
    door(false)
    $<HTMLInputElement>('.door input').value = label
    $('.door input[type=password]').focus()
    return
  }
  show('invite', display(label))
  const message = el('p', 'This room is open to everyone.')
  panel.append(
    message,
    button('Join room', () => void enterRoom(label, false, '', message), 'primary'),
  )
}
function room() {
  glimpses.clear()
  const top = modal === 'room' && dialog.open ? panel.scrollTop : 0
  show('room', display(roomName))
  if (!live.online) panel.append(el('p', 'Waiting for a connection…'))
  else if (!others().length) {
    panel.append(el('p', 'You have the room to yourself. Invite someone to read alongside you.'))
  } else {
    panel.append(el('h4', 'Here now'))
    for (const r of others()) {
      const row = button(
        '',
        () => {
          const latest = writers().find((reader) => reader.id === r.id)
          if (latest) choose(latest, latest.id)
        },
        'entry',
      )
      const label = el('div', '', 'label')
      label.append(el('h3', r.name), el('small', book(r.book)!.title))
      if (!r.following) {
        const line = el('div', '', 'glimpse')
        label.append(line)
        void load(r.book)
          .then((edition) => {
            if (!line.isConnected) return
            glimpses.set(r.id, { line, edition })
            updatePassages()
          })
          .catch(() => line.remove())
      }
      const what =
        r.following === live.id
          ? 'Following you'
          : r.following
            ? 'Watching'
            : following === r.id
              ? 'Following'
              : 'Follow'
      row.append(dot(r.color), label, el('span', what, 'tag'), icon(Eye))
      row.disabled = !!r.following || following === r.id
      panel.append(row)
    }
  }
  panel.append(
    button(
      'Copy an invitation',
      () =>
        void copyLink(
          '#join/' + (closed ? 'closed' : 'open') + '/' + encodeURIComponent(roomName),
          true,
        ),
      'outline',
    ),
  )
  if (closed)
    panel.append(el('p', 'The invitation includes the room name. Send the password separately.'))
  panel.append(el('h4', 'Dogears'))
  const folds = live.folds.filter((f) => book(f.book))
  if (!folds.length)
    panel.append(el('p', 'Trace a mark beside a passage to leave it here for the next reader.'))
  for (const f of folds) {
    const row = button('', () => choose(f), 'entry fold')
    const quote = el('q', '…')
    const label = el('small', (f.id === live.id ? 'You' : f.name) + ' · ' + book(f.book)!.title)
    row.append(glyph(f.mark), quote, label)
    void load(f.book)
      .then((text) => {
        quote.textContent = clip(text.text, Math.min(f.offset, text.text.length - 1))
      })
      .catch(() => row.remove())
    panel.append(row)
    if (f.id === live.id)
      panel.append(
        button(
          'Remove my dogear',
          () => {
            marking = true
            connection.fold(null)
          },
          'remove',
        ),
      )
  }
  panel.scrollTop = top
}
function help() {
  show('help', 'How it works')
  const guide = [
    [
      Keyboard,
      'Type what you see',
      'Every character moves you forward. Case doesn’t matter and mistakes disappear at the next word. Press Enter or Space at ↵.',
    ],
    [
      UsersRound,
      'Read together',
      'Your name, book and cursor are visible to your room. Your keystrokes stay private. Follow someone to watch them read without losing your spot.',
    ],
    [
      Bookmark,
      'Leave a dogear',
      'Trace a flame, tear or star beside a passage. You get one mark per room to move between books. Your private place in each book is saved separately on this browser.',
    ],
  ] as const
  for (const [glyph, title, text] of guide) {
    const section = el('div', '', 'guide')
    const body = el('div', '')
    body.append(el('h3', title), el('p', text))
    section.append(icon(glyph), body)
    panel.append(section)
  }
  const credit = el('div', 'Inspired by ', 'credit')
  const scribe = document.createElement('a')
  scribe.href = 'https://github.com/miguelvalente/scribe'
  scribe.target = '_blank'
  scribe.rel = 'noopener'
  scribe.textContent = 'Scribe by Miguel Valente'
  const hirsel = document.createElement('a')
  hirsel.href = 'https://github.com/hirsel-lang/hirsel'
  hirsel.textContent = 'Hirsel'
  credit.append(scribe, '. Built with ', hirsel, '.')
  panel.append(credit)
  panel.append(el('h4', 'Shortcuts'))
  for (const [key, text] of [
    ['Ctrl B', 'Library'],
    ['Ctrl G', 'Chapters'],
    ['Ctrl U', 'Restart paragraph'],
    ['Alt ⌫', 'Erase word'],
    ['Esc', 'Undo a jump or open the room'],
  ]) {
    const row = el('div', text, 'combo')
    row.append(el('kbd', key))
    panel.append(row)
  }
}
function profile() {
  show('profile', 'Your seat')
  const form = document.createElement('form')
  const name = nameInput.cloneNode() as HTMLInputElement
  name.removeAttribute('id')
  name.value = me
  name.className = 'field'
  const picker = el('div', '', 'picker')
  let selected = myColor
  const pick = (i: number) => {
    selected = i
    Array.from(picker.children).forEach((el, j) =>
      el.replaceChildren(...(i === j ? [icon(Check)] : [])),
    )
  }
  colors.forEach((color, i) => {
    const btn = button('', () => pick(i))
    btn.setAttribute('aria-label', ['Rust', 'Pine', 'Blue', 'Rose', 'Ochre', 'Iris'][i])
    btn.style.background = color
    picker.append(btn)
  })
  pick(selected)
  const submit = button('Save', () => {}, 'primary')
  submit.type = 'submit'
  form.append(name, picker, submit)
  form.onsubmit = (e) => {
    e.preventDefault()
    me = name.value.trim()
    myColor = selected
    store.set('name', me)
    store.set('color', String(myColor))
    status()
    sharePosition()
    dialog.close()
  }
  panel.append(form, button('Leave room', leave, 'remove'))
}
function leave() {
  if (!active) return
  connection.close()
  location.assign(location.pathname)
}
async function share() {
  const spot = active ? position() : choice
  await copyLink('#' + spot.book + '/' + spot.offset, false)
}
async function copyLink(fragment: string, invite: boolean) {
  const url = location.origin + location.pathname + fragment
  try {
    await navigator.clipboard.writeText(url)
    if (invite) dialog.close()
    notify(invite ? 'Invitation copied' : 'Passage link copied')
  } catch {
    show('link', invite ? 'Room invitation' : 'Share this passage')
    const field = document.createElement('input')
    field.value = url
    field.className = 'field'
    field.readOnly = true
    panel.append(field)
    field.select()
  }
}
function fold() {
  if (!live.online) {
    notify('Reconnect to leave a dogear.')
    return
  }
  const spot = position()
  show('mark', 'Leave a dogear')
  const description = el(
    'p',
    mine() ? 'Your new mark will replace your old one.' : 'You have one mark to leave in this room.',
  )
  const quote = el('q', clip(ed.text, Math.min(pen.offset, ed.text.length - 1)))
  const options = el('div', '', 'motifs')
  const stage = el('div', '', 'tracing')
  function select(index: number) {
    Array.from(options.children).forEach((el, i) =>
      el.setAttribute('aria-pressed', String(i === index)),
    )
    const pad = trace(index, () => {
      if (!live.online) {
        dialog.close()
        notify('Connection interrupted. Try again.')
        return
      }
      marking = true
      connection.fold({ ...spot, name: me, color: myColor, mark: index })
      dialog.close()
    })
    stage.replaceChildren(pad, el('small', 'Follow the dot with your finger or mouse, or hold Space.'))
    pad.focus({ preventScroll: true })
  }
  shapes.forEach(({ name }, i) => {
    const option = button(name, () => select(i))
    option.setAttribute('aria-label', name)
    option.prepend(glyph(i))
    options.append(option)
  })
  panel.append(description, quote, options, stage)
  if (mine())
    panel.append(
      button(
        'Remove my dogear',
        () => {
          marking = true
          connection.fold(null)
          dialog.close()
        },
        'remove',
      ),
    )
  select(0)
}
const actions: Record<string, () => void> = {
  library,
  help,
  room,
  rooms,
  profile,
  chapters,
  share,
  fold,
  theme: () => theme(true),
  close: () => dialog.close(),
  back: () => atlas.close(),
  dice: () => {
    const names = [
      'Fern',
      'Rook',
      'Juniper',
      'Bramble',
      'Kit',
      'Pip',
      'Finch',
      'Wren',
      'Robin',
      'Scout',
      'Clover',
      'Olive',
    ]
    const options = names.filter((name) => name !== nameInput.value)
    nameInput.value = options[Math.floor(Math.random() * options.length)]
    nameInput.focus()
  },
  join: () => {
    previous = own
    void go(position())
  },
  return: () => void go(own),
}
document.querySelectorAll<HTMLButtonElement>('[data-do]').forEach(
  (b) =>
    (b.onclick = () => {
      actions[b.dataset.do!]()
      if (!dialog.open) focus()
    }),
)

acceptInvitation()
