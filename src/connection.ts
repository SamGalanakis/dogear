import { Client, type State } from '../.local/sdk/client/live.js'
import { MemoryStorage } from '../.local/sdk/client/memory.js'
import { bind, identity, kind, stub, want } from '../.local/sdk/main/entries.js'

export type Reader = {
  id: string
  name: string
  color: number
  book: string
  offset: number
  following: string
}
export type Fold = {
  mark: number
  id: string
  name: string
  color: number
  book: string
  offset: number
}
export type LiveState = {
  id: string
  online: boolean
  readers: Reader[]
  folds: Fold[]
  rooms: string[]
}

const KEY_ITEM = 'dogear:key'
const MOVE_INTERVAL_MS = 50
const RETRY_MIN_MS = 500
const RETRY_MAX_MS = 10_000
const LIVE_STATES: ReadonlySet<State> = new Set(['Connecting', 'Ready', 'Backoff', 'CredentialNeeded'])
const text = new TextDecoder()

function freshKey(): string {
  const raw = crypto.getRandomValues(new Uint8Array(32))
  return btoa(String.fromCharCode(...raw))
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=+$/, '')
}

// The visitor's bearer key: whoever holds it owns that visitor's cursor and fold.
function visitorKey(): string {
  try {
    const saved = localStorage.getItem(KEY_ITEM)
    if (saved && /^[A-Za-z0-9_-]{43}$/.test(saved)) return saved
    const key = freshKey()
    localStorage.setItem(KEY_ITEM, key)
    return key
  } catch {
    return freshKey()
  }
}

function placeUrl(): string {
  const url = new URL('/hirsel', location.href)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  return url.href
}

const u32 = (n: number) => Math.min(0xffff_ffff, Math.max(0, Math.trunc(Number.isFinite(n) ? n : 0)))
const color = (n: number) => Math.min(0xff_ffff, u32(n))

type Api = ReturnType<typeof bind>
type Position = Omit<Reader, 'id'>
type FoldInput = Omit<Fold, 'id'>
type Membership = ReturnType<Api['room']['modules']['main']['entries']['readers']>
type Session = {
  client: Client
  api: Api
  stops: Array<() => void>
  room?: Membership
  unseat?: () => void
}

export const commons = 'the reading room'
export async function closedRoom(name: string, password: string) {
  const bytes = new TextEncoder()
  const material = await crypto.subtle.importKey('raw', bytes.encode(password), 'PBKDF2', false, [
    'deriveBits',
  ])
  const key = await crypto.subtle.deriveBits(
    { name: 'PBKDF2', hash: 'SHA-256', salt: bytes.encode('dogear/v1/' + name), iterations: 600000 },
    material,
    256,
  )
  return '!' + Array.from(new Uint8Array(key), (b) => b.toString(16).padStart(2, '0')).join('')
}
export function connect(onState: (s: LiveState) => void) {
  let rooms: string[] = []
  let address = commons
  const key = new TextEncoder().encode(visitorKey())
  let id = ''
  let online = false
  let readers: Reader[] = []
  let folds: Fold[] = []
  let session: Session | undefined
  let closed = false
  let retryMs = RETRY_MIN_MS
  let retryTimer: ReturnType<typeof setTimeout> | undefined
  let position: Position | undefined
  let lastSent = 0
  let moveTimer: ReturnType<typeof setTimeout> | undefined
  let pendingFold: { value: FoldInput | null } | undefined
  let emitQueued = false

  const emit = () => {
    if (emitQueued || closed) return
    emitQueued = true
    queueMicrotask(() => {
      emitQueued = false
      if (!closed) onState({ id, online, readers, folds, rooms })
    })
  }

  const readRoster = (room: Session['room']) => {
    if (!room) return
    const latest = new Map<string, [number, Reader]>()
    for (const [peer, { caller, state }] of room.peers()) {
      if (!state) continue
      const who = text.decode(caller.subject)
      const seen = latest.get(who)
      if (seen && seen[0] > peer) continue
      latest.set(who, [
        peer,
        {
          id: who,
          name: state.name,
          color: state.color,
          book: state.book,
          offset: state.offset,
          following: state.following,
        },
      ])
    }
    readers = [...latest.values()].map(([, reader]) => reader)
    emit()
  }

  const readFolds = (
    sub: ReturnType<Api['subscribeDecoded']['modules']['main']['entries']['folds']>,
  ) => {
    const rows = sub.rows('folds')
    if (rows.tag !== 'Ready') return
    folds = rows.value.flatMap((row) =>
      row.value.tag === 'Some' ? [{ id: row.key.slice(-24), ...(row.value.value as FoldInput) }] : [],
    )
    emit()
  }

  const sendPosition = () => {
    moveTimer = undefined
    const room = session?.room
    if (!room || !position) return
    lastSent = performance.now()
    room.set(position)
  }

  const sendFold = (value: FoldInput | null) => {
    const current = session
    if (!current || current.client.state !== 'Ready') {
      pendingFold = { value }
      return
    }
    pendingFold = undefined
    const arg = value === null ? { tag: 'None' as const } : { tag: 'Some' as const, value }
    current.api.call.modules.main.entries.set_fold({ room: address, fold: arg }).then(
      (outcome) => {
        if (outcome.tag !== 'Returned' || outcome.value.tag !== 'Ok')
          console.warn('dogear: fold refused', outcome)
      },
      (error) => console.warn('dogear: fold failed', error),
    )
  }

  const learnId = (current: Session) => {
    if (id) return
    current.api.call.modules.main.entries.whoami(undefined).then(
      (outcome) => {
        if (outcome.tag === 'Returned' && outcome.value.tag === 'Ok' && !id) {
          id = outcome.value.value
          emit()
        }
      },
      () => {},
    )
  }

  const teardown = () => {
    const current = session
    session = undefined
    if (!current) return
    current.unseat?.()
    for (const stop of current.stops) stop()
    void current.client.close().catch(() => {})
  }

  const reopen = () => {
    teardown()
    online = false
    readers = []
    emit()
    if (closed || retryTimer) return
    retryTimer = setTimeout(() => {
      retryTimer = undefined
      void open()
    }, retryMs)
    retryMs = Math.min(RETRY_MAX_MS, retryMs * 2)
  }

  function sit(current: Session) {
    current.unseat?.()
    readers = []
    folds = []
    const { api } = current
    const foldSub = api.subscribeDecoded.modules.main.entries.folds(address, () => {
      if (current.room === room) readFolds(foldSub)
    })
    const room: Membership = api.room.modules.main.entries.readers(address, {
      onPeers: () => {
        if (current.room === room) readRoster(room)
      },
      onSeat: () => {
        if (current.room === room) readRoster(room)
      },
    })
    current.room = room
    current.unseat = () => {
      current.room = undefined
      room.leave()
      foldSub.unsubscribe()
    }
    if (position) room.set(position)
    emit()
  }
  const open = async () => {
    if (closed) return
    let client: Client
    try {
      client = await Client.open({
        url: placeUrl(),
        identity,
        kinds: kind,
        wants: want,
        stubs: stub,
        storage: new MemoryStorage(),
        credential: async () => key,
      })
    } catch (error) {
      console.warn('dogear: cannot open the Place connection', error)
      reopen()
      return
    }
    if (closed) {
      void client.close().catch(() => {})
      return
    }
    const api = bind(client)
    const current: Session = { client, api, stops: [] }
    session = current

    const directory = api.subscribeDecoded.modules.main.entries.directory(undefined, () => {
      const rows = directory.rows('rooms')
      if (rows.tag === 'Ready') {
        rooms = rows.value.flatMap((row) => (row.value.tag === 'Some' ? [row.key] : []))
        emit()
      }
    })
    current.stops.push(() => directory.unsubscribe())
    sit(current)

    const changed = (state: State) => {
      if (session !== current) return
      const ready = state === 'Ready'
      if (ready) {
        retryMs = RETRY_MIN_MS
        learnId(current)
        readRoster(current.room)
        if (pendingFold) sendFold(pendingFold.value)
      } else if (!LIVE_STATES.has(state)) {
        console.warn(`dogear: Place connection ended (${state}); reconnecting`)
        reopen()
        return
      }
      if (online !== ready) {
        online = ready
        emit()
      }
    }
    current.stops.push(client.observeState(changed))
    changed(client.state)
  }

  void open()

  return {
    async enter(room: string, create: boolean) {
      const current = session
      if (!current || !online) throw new Error('Waiting for a connection.')
      const result = await current.api.call.modules.main.entries.enter_room({ room, create })
      if (current !== session || result.tag !== 'Returned')
        throw new Error('Could not enter the room. Try again.')
      if (result.value.tag !== 'Ok') {
        if (result.value.value.tag === 'Occupied') throw new Error('That room exists. Join it instead.')
        throw new Error('Check the room name and password.')
      }
      if (address === room) return
      address = room
      position = undefined
      pendingFold = undefined
      sit(current)
    },
    move(r: Position) {
      if (closed) return
      position = {
        name: String(r.name),
        color: color(r.color),
        book: String(r.book),
        offset: u32(r.offset),
        following: String(r.following ?? ''),
      }
      if (moveTimer) return
      const wait = MOVE_INTERVAL_MS - (performance.now() - lastSent)
      if (wait <= 0) sendPosition()
      else moveTimer = setTimeout(sendPosition, wait)
    },
    fold(f: FoldInput | null) {
      if (closed) return
      sendFold(
        f === null
          ? null
          : {
              mark: f.mark,
              name: String(f.name),
              color: color(f.color),
              book: String(f.book),
              offset: u32(f.offset),
            },
      )
    },
    close() {
      if (closed) return
      closed = true
      if (moveTimer) clearTimeout(moveTimer)
      if (retryTimer) clearTimeout(retryTimer)
      teardown()
    },
  }
}
