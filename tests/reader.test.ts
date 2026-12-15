import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { edition, Pen, chapterOf, clip, wrap, type Book } from '../src/text.ts'

test('case, forgiveness, correction and word boundaries', () => {
  const p = new Pen('From my father.')
  for (const key of 'fRoZ') p.type(key)
  assert.deepEqual([...p.mistakes], [3])
  p.erase()
  assert.equal(p.mistakes.size, 0)
  p.type('Z')
  p.type(' ')
  assert.equal(p.mistakes.size, 0)
  assert.equal(p.offset, 5)
  p.type('z')
  p.erase(true)
  assert.equal(p.offset, 5)
  assert.equal(p.mistakes.size, 0)
  p.erase(true)
  assert.equal(p.offset, 0)
  p.erase()
  assert.equal(p.offset, 0)
})
test('paragraph ends are one key, chapter positions reversible', () => {
  const ed = edition([
    { text: 'A\n\nB', title: 'I' },
    { text: 'C', title: 'II' },
  ])
  const p = new Pen(ed.text)
  p.type('\n')
  assert.equal(p.offset, 0)
  p.type('a')
  p.type('b')
  assert.equal(p.offset, 1)
  p.type('\n')
  p.type('b')
  assert.equal(chapterOf(ed, p.offset), 0)
  p.type(' ')
  assert.equal(chapterOf(ed, p.offset), 1)
  p.erase()
  assert.equal(chapterOf(ed, p.offset), 0)
  p.type('\n')
  p.type('c')
  p.type('d')
  assert.equal(p.offset, ed.text.length)
})
test('a passage includes the word at the cursor', () => {
  assert.equal(clip('The sea. I am here. A coda.', 12), 'I am here.')
})
const books: Book[] = JSON.parse(readFileSync('public/books/catalog.json', 'utf8'))
for (const b of books)
  test(b.title + ' has no lost glyphs across screen widths and chapter boundaries', () => {
    const ed = edition(JSON.parse(readFileSync('public/books/' + b.id + '.json', 'utf8')))
    assert.equal(ed.starts.length, b.chapters)
    assert.match(ed.text, /^[ -~\n]+$/)
    assert.equal(ed.text.split(/\s+/).length, b.words)
    for (const cols of [19, 58, 102]) {
      let offset = 0
      for (const [index, start] of ed.starts.entries()) {
        assert.equal(chapterOf(ed, start), index)
        for (const row of wrap(ed.text, start, ed.starts[index + 1] ?? ed.text.length, cols)) {
          assert.equal(row.start, offset)
          assert.ok(row.end > offset && row.end - offset <= cols)
          assert.ok(!ed.text.slice(offset, row.end - 1).includes('\n'))
          offset = row.end
        }
      }
      assert.equal(offset, ed.text.length)
    }
  })
