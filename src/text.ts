export type Book = { id: string; title: string; author: string; chapters: number; words: number }
export type Chapter = { title: string; text: string }
export type Edition = { text: string; starts: number[]; chapters: Chapter[] }
export type Spot = { book: string; offset: number }
const editions = new Map<string, Promise<Edition>>()
export function edition(chapters: Chapter[]): Edition {
  const starts: number[] = []
  let length = 0
  const texts = chapters.map(({ text }) => {
    starts.push(length)
    text = text.replace(/\s*\n\s*/g, '\n')
    length += text.length + 1
    return text
  })
  return { text: texts.join('\n'), starts, chapters }
}
export function load(book: string) {
  if (!editions.has(book)) {
    editions.set(
      book,
      fetch('/books/' + book + '.json')
        .then(async (r) => edition(await r.json()))
        .catch((e) => {
          editions.delete(book)
          throw e
        }),
    )
  }
  return editions.get(book)!
}
export function chapterOf(ed: Edition, pos: number) {
  return ed.starts.findLastIndex((i) => i <= pos)
}
export function clip(text: string, pos: number) {
  const sample = text.slice(Math.max(0, pos - 160), pos)
  const from = Math.max(sample.lastIndexOf('. ') + 1, sample.lastIndexOf('\n') + 1)
  const start = pos - sample.length + (from || (pos > 160 ? sample.indexOf(' ', 100) + 1 : 0))
  const line = text
    .slice(start, start + 151)
    .trim()
    .split(/\n|(?<=[.!?]) /)[0]
  return line.length > 145 ? line.slice(0, 145).replace(/\s+\S*$/, '') + '…' : line
}

export class Pen {
  mistakes = new Set<number>()
  text: string
  offset: number
  constructor(text: string, offset = 0) {
    this.text = text
    this.offset = offset
  }
  type(ch: string) {
    const expected = this.text[this.offset]
    if (
      !expected ||
      (expected === '\n' && ch !== '\n' && ch !== ' ') ||
      (ch === '\n' && expected !== '\n')
    )
      return
    if (/\s/.test(expected)) this.mistakes.clear()
    else if (ch.toLowerCase() !== expected.toLowerCase()) this.mistakes.add(this.offset)
    this.offset++
  }
  erase(word = false) {
    let pos = this.offset
    if (word) {
      while (pos && /\s/.test(this.text[pos - 1])) pos--
      while (pos && !/\s/.test(this.text[pos - 1])) pos--
    } else if (pos) pos--
    while (this.offset > pos) this.mistakes.delete(--this.offset)
  }
}

// Reflow only the current chapter. Every space, including a wrap, has a cell.
export type Line = { start: number; end: number }
export function wrap(text: string, start: number, end: number, columns: number) {
  const lines: Line[] = []
  while (start < end) {
    const edge = Math.min(end, start + columns)
    const br = text.slice(start, edge).indexOf('\n')
    const space = text.lastIndexOf(' ', edge - 1)
    const stop = br >= 0 ? start + br + 1 : edge === end || space < start ? edge : space + 1
    lines.push({ start, end: stop })
    start = stop
  }
  return lines
}
