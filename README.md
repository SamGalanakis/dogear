<p align="center"><img src="public/exlibris.svg" alt="The sun setting over a temple by the sea" width="460"></p>

# Dogear

[Enter the reading room](https://hirsel-dogear.fly.dev)

Dogear is a place to type your way through a book with other people. Pick a name, open *Meditations*, and type the first line. Case doesn't matter. A mistake lasts for the word you're on. Come back tomorrow and the cursor will still be where you left it.

**Inspired by [Scribe](https://github.com/miguelvalente/scribe) by Miguel Valente.** The idea of typing a whole book, the forgiving rhythm, the exact bookmark and the opening choice of Marcus Aurelius come from Scribe. Dogear is an independent web implementation.

## Finding company

Open **Explore** to see the books as a chart. Choose an island to read, or a name to watch the page move under someone else's cursor. You can start typing from their line or return to your own. The compass finds a passage another reader left behind.

There's no chat. Choose the bookmark, then trace a flame, a tear or a star. You have one public mark. Leaving it somewhere new lifts it from the previous page. Your private bookmarks are independent of this mark.

The six [reading editions](BOOKS.md) are included. The typefaces are Newsreader, DM Sans and IBM Plex Mono. Interface icons come from Lucide.

## How it works

One [Hirsel](https://github.com/hirsel-lang/hirsel) Place serves the site and the WebSocket on the same port. A Room carries each reader's latest book and position. The browser sends the position, never the typed letters or the strokes of a drawing. A Store table keeps the marks and a live query distributes changes. The Fly image contains the native executable and static assets.

The name, book, cursor and chosen mark are public. The browser stores a random visitor key, your display preferences and the last position in each book. Treat the key as private. Clearing site data loses your places and your ability to move the old mark.

The page renders a short window of HTML lines with HTML-in-Canvas where available. Other browsers lay out those same lines directly. An independent canvas paints the cursors and marginalia.

## Keyboard

| Key | Action |
| --- | --- |
| Enter or Space at ↵ | Next paragraph |
| Alt + Backspace | Erase one word |
| Ctrl + U | Restart the paragraph |
| Ctrl + G | Go to a chapter |
| Ctrl + B | Explore |
| Esc | Close a panel, undo a jump, or look around the room |
| Hold Space while tracing | Draw a mark without a pointer |
