<p align="center"><img src="public/exlibris.svg" alt="The sun setting over a temple by the sea" width="460"></p>

# Dogear

[Walk into the library](https://hirsel-dogear.fly.dev)

Six books share a sea. Click an island, sign your name and type the line in front of you. If you start in the middle of the map, the first book is *Meditations* by Marcus Aurelius. Case doesn't matter. A mistake lasts for the word you're on. Come back tomorrow and the cursor will still be where you left it.

**Inspired by [Scribe](https://github.com/miguelvalente/scribe) by Miguel Valente.** The idea of typing a whole book, the forgiving rhythm, the exact bookmark and the opening choice of Marcus Aurelius come from Scribe. Dogear is an independent web implementation.

## Finding company

A name on an island means someone is reading there. Choose the name to watch the page move under their cursor. You can start typing from their line or return to your own. Select the engraving above the book title to return to the map.

Choose the bookmark, then trace a flame, a tear or a star. Each reader has one mark per room. Leaving it somewhere new lifts it from the previous page. The mark stays when you leave. The little boat and the compass take you to a passage someone marked, or another book when the margins are empty.

Open the room name at the top of the map to change rooms. Anyone can see and join an **open room**. **Closed rooms** stay out of the directory. Share the room name and password privately, or copy an invitation from the readers list and send the password separately. A passage link shares only a book and a position.

The six [reading editions](BOOKS.md) are included. The typefaces are Newsreader, DM Sans and IBM Plex Mono. Interface icons come from Lucide. The illustrations are plotted from scratch by [engrave.py](scripts/engrave.py) and [islands.py](scripts/islands.py).

## How it works

One [Hirsel](https://github.com/hirsel-lang/hirsel) Place serves the site and the WebSocket on port 8080. Hirsel Rooms carry each reader's latest position. Typing updates the page immediately, with position broadcasts coalesced at 50 ms intervals. The browser sends the book and offset, never the typed letters or the strokes of a drawing. Room presence disappears on disconnect. Store tables keep the directory and marks. Live queries subscribe to just the open directory and the marks in the current room.

The page renders a short window of HTML lines with HTML-in-Canvas where available. Other browsers lay out those same lines directly. An independent canvas paints the cursors and marginalia.

The browser stores a random visitor key, your display preferences, name and last position in each book. Treat the key as private. Clearing site data loses your places and your ability to move the old mark. Names are chosen freely and can repeat.

Closed rooms use the combination of normalized room name and password. Web Crypto derives a room key using PBKDF2-SHA256 with 600,000 iterations. The server checks a digest of that key for room admission, reading marks and changing them. The room name and password stay out of the directory. An invitation puts the name in the URL fragment. Two passwords with the same name can identify two distinct rooms. Choose a strong, unique password. Anyone with the room key can join. The server can read shared activity and there is no password recovery.

## Run locally

Use Linux x86-64, Node 24 or newer for the build tools, Python 3, Git, gzip and Docker. The native toolchain is pinned in [.hirsel-version](.hirsel-version). If you have that build already, set `HIRSEL` to the absolute path of its executable and skip the bootstrap step. Building Hirsel from source can take a while. See [Hirsel's build notes](https://github.com/hirsel-lang/hirsel/blob/5a713bce20973cf31dbe0e48923bdc0980c27bf9/tools/buck2/README.md) for host setup.

```sh
npm ci
scripts/bootstrap
export HIRSEL="$(cat .local/kit)/hirsel"
scripts/build
docker build -t dogear .local/image
docker run --rm -p 127.0.0.1:8080:8080 -v dogear-data:/app/data \
  --entrypoint /app/dogear dogear --origin http://127.0.0.1:8080 \
  --origin http://127.0.0.1:5173
```

Open [the local library](http://127.0.0.1:8080). The build generates the TypeScript client from the same package as the server. For frontend development run `npm run dev` alongside the container. Vite forwards the Hirsel WebSocket to port 8080.

```sh
npm test
npx playwright install chromium
npm run test:browser
```

Browser tests use the local library and create rooms in its volume. Use a disposable development volume. To change the server release on an existing volume, stop the old writer and follow Hirsel's [standalone install instructions](https://github.com/hirsel-lang/hirsel/blob/5a713bce20973cf31dbe0e48923bdc0980c27bf9/core/std/api/runner.md). Pass the browser origin to Dogear on store launches too.

## Fly

`scripts/deploy` builds locally and calls the Fly CLI. For a separate deployment, change the application name in [fly.toml](fly.toml) and the permitted browser origin in the [Dockerfile](deploy/Dockerfile). Use one machine backed by a volume named `dogear_data`. The scratch image contains the native executable and static assets. Fly terminates TLS.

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
