#!/usr/bin/env python3
"""Build public/books/*.json and catalog.json from Project Gutenberg plain-text sources.

Usage: python3 -I scripts/books.py [--cache DIR]

Downloads each source once into the cache directory (default /tmp/dogear-src),
cuts the Gutenberg header/footer and all front/back matter, splits on the real
chapter headings, strips apparatus (illustrations, footnotes, editorial
brackets, italic underscores), normalizes typography to plain ASCII and
writes one JSON file per book. Fails loudly if any book does not come out with
its expected chapter count or contains a character outside printable ASCII.
"""

import json
import os
import re
import sys
import unicodedata
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "public", "books")


def fetch(cache, ebook):
    path = os.path.join(cache, f"pg{ebook}.txt")
    if not os.path.exists(path):
        url = f"https://www.gutenberg.org/cache/epub/{ebook}/pg{ebook}.txt"
        req = urllib.request.Request(url, headers={"User-Agent": "books-builder"})
        with urllib.request.urlopen(req) as r, open(path, "wb") as f:
            f.write(r.read())
    with open(path, encoding="utf-8-sig") as f:
        text = f.read().replace("\r\n", "\n")
    start = re.search(r"^\*\*\* START OF THE PROJECT GUTENBERG EBOOK .*$", text, re.M)
    end = re.search(r"^\*\*\* END OF THE PROJECT GUTENBERG EBOOK .*$", text, re.M)
    return text[start.end():end.start()]


# ---------------------------------------------------------------- typography

CHAR_MAP = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "″": '"',
    "—": "--", "―": "--", "–": "-", "‐": "-", "‑": "-",
    "…": "...", " ": " ", "­": "",
    "æ": "ae", "Æ": "Ae", "œ": "oe", "Œ": "Oe",
    "£": "L", "·": "", "‎": "", "‏": "",
}


def ascii_text(s):
    s = "".join(CHAR_MAP.get(c, c) for c in s)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s


def clean_inline(s):
    s = re.sub(r"/\*\s*(?:NIND|RIGHT)?|\*/", "", s)  # transcriber layout markup
    s = re.sub(r"\s*\*(?:\s+\*)+\s*", " ... ", s)   # "* * *" elisions in quotations
    s = s.replace("*", "").replace("+", "")          # footnote / correction markers
    s = re.sub(r"\[Greek:[^\]]*\]", "", s)          # untypable transliterations
    s = re.sub(r"\[[A-Z]\]", "", s)                  # footnote markers [A]
    s = re.sub(r"\[(\d+)\]", "", s)                  # numeric footnote markers
    s = s.replace("[", "").replace("]", "")          # editorial brackets: keep words
    s = s.replace("_", "")                           # italics markers
    s = ascii_text(s)
    s = re.sub(r"-{3,}", "--", s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r" +([,;:.!?])", r"\1", s)
    s = re.sub(r"\.\.\.\.+", "...", s)
    return s.strip()


def paragraphs(block, footnotes=False, strip_numbers=False, drop_starred=False):
    """Split a chapter body into cleaned paragraphs.

    Prose paragraphs are unwrapped onto one line. Verse (mixed indentation,
    or short lines that are indented or run to three or more) keeps its line
    breaks as single newlines. With footnotes=True, an indented paragraph
    opening with [A]-style markers starts a footnote run that lasts until the
    next unindented paragraph, and the whole run is dropped.
    """
    block = re.sub(r"\[Illustration(?:[^\[\]]|\[[^\]]*\])*\]", "\n\n", block)
    out = []
    in_note = False
    for raw in re.split(r"\n\s*\n", block):
        lines = [l for l in raw.split("\n") if l.strip()]
        if not lines:
            continue
        indented = all(re.match(r"\s{2,}\S", l) for l in lines)
        some_indented = any(re.match(r"\s{2,}\S", l) for l in lines)
        longest = max(len(l.strip()) for l in lines)
        verse = len(lines) > 1 and ((some_indented and not indented)
                                       or (longest < 58 and (indented or len(lines) > 2)))
        if footnotes:
            if re.match(r"\s*\[[A-Z]\]\s", lines[0]):
                if not indented:
                    continue                         # unindented one-paragraph note
                in_note = True
            if in_note and indented:
                continue
            in_note = False
        if verse:
            text = "\n".join(clean_inline(l) for l in lines)
        else:
            text = clean_inline(" ".join(l.strip() for l in lines))
        if strip_numbers:
            text = re.sub(r"^\d+\.\s+", "", text)
        text = "\n".join(l for l in text.split("\n") if l.strip())
        if drop_starred and raw.lstrip().startswith("*") and not raw.lstrip().startswith("* *"):
            continue                                 # author's footnote paragraph
        if text and re.search(r"[A-Za-z0-9]", text):
            out.append(text)
    return out


def split_on(body, pattern, flags=re.M):
    """Return [(match, chapter_body)] for each heading match."""
    ms = list(re.finditer(pattern, body, flags))
    return [(m, body[m.end():(ms[i + 1].start() if i + 1 < len(ms) else len(body))])
            for i, m in enumerate(ms)]


def roman(n):
    vals = [(10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    s = ""
    for v, r in vals:
        while n >= v:
            s += r
            n -= v
    return s


def title_case(s):
    small = {"of", "the", "at", "a", "an", "and", "in", "on", "to", "for"}
    words = s.lower().split()
    return " ".join(w if i and w in small else
                    (w[:1].upper() + w[1:]) if not w.startswith(("mr.", "dr.")) else w.capitalize()
                    for i, w in enumerate(words))


# ------------------------------------------------------------------- books

def meditations(cache):
    body = fetch(cache, 15877)
    start = body.index("\nTHE THOUGHTS\n\nOF\n\nMARCUS AURELIUS")
    body = body[start:body.index("\nINDEXES.\n")]
    body = re.sub(r"\n {12,}\S[^\n]*\d+\.(?=\n)", "", body)  # right-set source citations
    body = re.sub(r" ?\((?:see |comp\. )?[ivxl]+\. ?\d+[^()\n]*\)", "", body, flags=re.I)  # cross-refs
    chapters = []
    for m, text in split_on(body, r"^([IVX]+)\.\n"):
        paras = paragraphs(text, footnotes=True, strip_numbers=True)
        chapters.append({"title": f"Book {m.group(1)}", "text": "\n\n".join(paras)})
    return chapters


def alice(cache):
    body = fetch(cache, 11)
    body = body[body.index("\nCHAPTER I.\nDown the Rabbit-Hole"):]
    body = body[:body.rindex("THE END")]
    body = body.replace("[later editions continued as follows\n", "")  # transcriber note
    chapters = []
    for m, text in split_on(body, r"^CHAPTER ([IVXL]+)\.\n(.+)\n"):
        chapters.append({"title": f"{m.group(1)}. {ascii_text(m.group(2).strip())}",
                         "text": "\n\n".join(paragraphs(text))})
    return chapters


def pride(cache):
    body = fetch(cache, 1342)
    first = body.index("It is a truth universally acknowledged")
    body = "\nCHAPTER I.\n" + body[first:body.rindex("CHISWICK PRESS")]
    chapters = []
    for m, text in split_on(body, r"^CHAPTER ([IVXLC]+)\.?\s*$", re.M | re.I):
        chapters.append({"title": f"Chapter {m.group(1).upper()}",
                         "text": "\n\n".join(paragraphs(text))})
    return chapters


def frankenstein(cache):
    body = fetch(cache, 84)
    body = body[re.search(r"^Letter 1\n", body, re.M).start():]
    chapters = []
    for m, text in split_on(body, r"^(Letter|Chapter) (\d+)\n"):
        chapters.append({"title": f"{m.group(1)} {m.group(2)}",
                         "text": "\n\n".join(paragraphs(text))})
    return chapters


JEKYLL_HEADINGS = [
    "STORY OF THE DOOR", "SEARCH FOR MR. HYDE", "DR. JEKYLL WAS QUITE AT EASE",
    "THE CAREW MURDER CASE", "INCIDENT OF THE LETTER", "INCIDENT OF DR. LANYON",
    "INCIDENT AT THE WINDOW", "THE LAST NIGHT", "DR. LANYON’S NARRATIVE",
    "HENRY JEKYLL’S FULL STATEMENT OF THE CASE",
]


def jekyll(cache):
    body = fetch(cache, 43)
    body = body[body.index("\n" + JEKYLL_HEADINGS[0] + "\n"):]
    pat = r"^(" + "|".join(re.escape(h) for h in JEKYLL_HEADINGS) + r")\n"
    chapters = []
    for m, text in split_on(body, pat):
        name = title_case(ascii_text(m.group(1)))
        chapters.append({"title": name, "text": "\n\n".join(paragraphs(text))})
    return chapters


def moby(cache):
    body = fetch(cache, 2701)
    first = body.index("CHAPTER 1. Loomings.")
    body = body[body.index("CHAPTER 1. Loomings.", first + 1) - 1:]
    body = re.sub(r"^(CHAPTER \d+\. .*)\n(\S.*)$", r"\1 \2", body, flags=re.M)
    chapters = []
    for m, text in split_on(body, r"^(?:CHAPTER (\d+)\. (.+?)\.?|(Epilogue))\n"):
        if m.group(3):
            title = "Epilogue"
        else:
            title = f"{m.group(1)}. {ascii_text(m.group(2).strip())}"
        chapters.append({"title": title, "text": "\n\n".join(paragraphs(text, drop_starred=True))})
    return chapters


BOOKS = [
    # id, builder, title, author, expected chapters
    ("meditations", meditations, "Meditations", "Marcus Aurelius", 12),
    ("alice", alice, "Alice's Adventures in Wonderland", "Lewis Carroll", 12),
    ("pride", pride, "Pride and Prejudice", "Jane Austen", 61),
    ("frankenstein", frankenstein, "Frankenstein", "Mary Shelley", 28),
    ("jekyll", jekyll, "Strange Case of Dr Jekyll and Mr Hyde", "Robert Louis Stevenson", 10),
    ("moby", moby, "Moby-Dick", "Herman Melville", 136),
]


def main():
    cache = "/tmp/dogear-src"
    if "--cache" in sys.argv:
        cache = sys.argv[sys.argv.index("--cache") + 1]
    os.makedirs(cache, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    catalog = []
    ok = True
    for slug, build, title, author, expected in BOOKS:
        chapters = build(cache)
        words = 0
        for ch in chapters:
            bad = sorted({c for c in ch["text"] + ch["title"] if not (" " <= c <= "~" or c == "\n")})
            if bad:
                ok = False
                print(f"{slug}/{ch['title']}: non-ASCII {bad!r}", file=sys.stderr)
            if not ch["text"]:
                ok = False
                print(f"{slug}/{ch['title']}: empty", file=sys.stderr)
            words += len(ch["text"].split())
        if len(chapters) != expected:
            ok = False
            print(f"{slug}: {len(chapters)} chapters, expected {expected}", file=sys.stderr)
        with open(os.path.join(OUT, f"{slug}.json"), "w", encoding="ascii") as f:
            json.dump(chapters, f, ensure_ascii=True, indent=1)
            f.write("\n")
        catalog.append({"id": slug, "title": title, "author": author,
                        "chapters": len(chapters), "words": words})
        print(f"{slug:13} {len(chapters):4} chapters {words:7} words")
    with open(os.path.join(OUT, "catalog.json"), "w", encoding="ascii") as f:
        json.dump(catalog, f, indent=1)
        f.write("\n")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
