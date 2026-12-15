# Books

The typing texts live in `public/books/`. `scripts/books.py` builds them from
Project Gutenberg plain-text editions. Rebuild with:

    python3 -I scripts/books.py            # sources cached in /tmp/dogear-src
    python3 -I scripts/books.py --cache DIR

The script downloads each source once, writes every `<id>.json` and
`catalog.json`, and exits non-zero if a book has the wrong chapter count, an
empty chapter, or any character outside printable ASCII.

## Format

- `public/books/catalog.json`: `[{id, title, author, chapters, words}]`, in
  display order. `words` counts whitespace-separated tokens in the chapter texts.
- `public/books/<id>.json`: `[{title, text}]`, one entry per chapter.
  - `title` is a short label (`Book I`, `Chapter XII`, `Letter 1`,
    `I. Down the Rabbit-Hole`, `1. Loomings`).
  - `text` holds no headings. Paragraphs are separated by `\n\n`. Prose is
    unwrapped onto one line per paragraph. Verse keeps its line breaks as a
    single `\n` (Alice's poems, the verse quotations in Frankenstein and the
    Meditations). Lines are trimmed, so no paragraph starts or ends with whitespace.

## Catalog

| id | Title | Author | Chapters | Words | Source |
|---|---|---|---|---|---|
| meditations | Meditations | Marcus Aurelius | 12 | 45,428 | [PG #15877](https://www.gutenberg.org/ebooks/15877), *Thoughts of Marcus Aurelius Antoninus*, tr. George Long (1862) |
| alice | Alice's Adventures in Wonderland | Lewis Carroll | 12 | 26,299 | [PG #11](https://www.gutenberg.org/ebooks/11) |
| pride | Pride and Prejudice | Jane Austen | 61 | 121,547 | [PG #1342](https://www.gutenberg.org/ebooks/1342) (George Allen 1894 edition) |
| frankenstein | Frankenstein | Mary Shelley | 28 | 74,919 | [PG #84](https://www.gutenberg.org/ebooks/84) (1818 text) |
| jekyll | Strange Case of Dr Jekyll and Mr Hyde | Robert Louis Stevenson | 10 | 25,531 | [PG #43](https://www.gutenberg.org/ebooks/43) |
| moby | Moby-Dick | Herman Melville | 136 | 205,837 | [PG #2701](https://www.gutenberg.org/ebooks/2701) |

All six texts are public domain in the United States. The source files are
Project Gutenberg eBooks. Because the Gutenberg header, footer and licence
text are removed, these files are no longer "Project Gutenberg" texts under
its trademark terms. The credit stays here, and the app should not use the
Gutenberg name.

### Why Jekyll and Hyde instead of The Metamorphosis

We found no Metamorphosis translation that is cleanly public domain.

- Gutenberg #5200, the David Wyllie translation, is marked "COPYRIGHTED Project Gutenberg eBook".
- Ian Johnston's translation carries copyright restrictions.
- The Muir (1933) and Lloyd (1937) translations may be public domain in the US
  only, and no clean public-domain-everywhere edition of either exists.

Stevenson's novella (1886) has a similar length (about 25k words) and similar
"transformation" themes, so we used it instead.

## What each book includes

- **meditations**: Books I to XII, starting "From my grandfather Verus I learned good
  morals...". Removed:
  - Long's biographical sketch, the essay on Marcus's philosophy, the contents
    page and both indexes.
  - All translator footnotes, both the indented `[A]` blocks with their
    continuation paragraphs and the unindented ones.
  - Footnote markers, `[Greek: ...]` transliterations, editorial
    cross-references such as `(vi. 28)` and right-set source citations
    (`HESIOD, Works and Days, 184.`).
  - Correction marks (`+`) and the section numbers (`2.`, `3.`, ...).

  The translator's square brackets are dropped but the words inside them are
  kept ("Verus [I learned]" becomes "Verus I learned").
- **alice**: Chapters I to XII. Removed: the contents list, "THE END" and the
  transcriber's "[later editions continued as follows" note. The stanzas that
  note introduces are kept.
- **pride**: Chapters I to LXI. Removed: the Saintsbury preface, the list of
  illustrations, all `[Illustration: ...]` blocks with their captions, the
  printer's colophon and the `/* NIND */` and `/* RIGHT */` layout markup
  around the letters.
- **frankenstein**: Letters 1 to 4 and Chapters 1 to 24. Removed: the contents list.
- **jekyll**: all 10 chapters. Removed: the contents list. The capitalised
  headings are turned into title case.
- **moby**: Chapters 1 to 135 and the Epilogue. Removed: the Etymology and
  Extracts (front matter quoting Hebrew and Greek) and Melville's own
  asterisked footnotes, both the markers and the note paragraphs. A `* * *`
  elision inside a quotation becomes `...`. The heading of chapter 73, which
  wraps onto a second line in the source, is joined. The stage directions in
  the dramatic chapters (40 and others) are kept, because they are part of
  the text.

## Typography normalization (all books)

| Source | Output |
|---|---|
| curly single quotes and apostrophes, prime | `'` |
| curly double quotes, double prime | `"` |
| em dash, horizontal bar, and runs of three or more hyphens | `--` |
| en dash, Unicode hyphens | `-` |
| ellipsis character | `...` (runs of 4 or more dots become `...`) |
| `ae` and `oe` ligatures | `ae`, `Ae`, `oe`, `Oe` |
| accented letters (é, ê, à, ô, ...) | base letter, after NFKD normalization |
| `£` | `L` (for example `L100,000`) |
| no-break space | space; runs of spaces and tabs collapse to one |
| soft hyphen, directional marks, middle dot | removed |
| `_italic_` underscores | removed |

Spaces before `, ; : . ! ?` are removed. Every output character is printable
ASCII (0x20 to 0x7E) or `\n`, and the build checks this.

Em dashes become `--` rather than `-` so that a dash between words
("purse--and") cannot be mistaken for a hyphenated compound. Pride and
Prejudice already uses `--` in its source, so this keeps all six books
consistent.
