# Regnum Chat Translator

[Español](../README.md) · **English** · [Deutsch](README.de.md) · [Português](README.pt.md) · [繁體中文](README.zh-TW.md)

Reads the Champions of Regnum chat panel off the screen, runs OCR over it and
translates it into a small always-on-top window. It also translates what you
want to say and puts it on the clipboard.

Screen reading only — no memory access, no packet handling, no game files
touched.

![The translator next to the game](app-window.png)

Setting it up means dragging two rectangles over the game: green for the chat
text, yellow for the tab bar.

![Selecting the chat area and the tab bar](area-selection.png)

---

### Platform support

| | Capture backend | Status |
|---|---|---|
| Linux / XWayland (GNOME, KDE Wayland) | `x11window` | verified |
| Linux / X11 | `mss` or `x11window` | works |
| Windows | `mss` | **not verified on real hardware** |
| Linux / pure Wayland window | none | unsupported |

On Wayland, `mss` returns a black frame and the GNOME screenshot D-Bus answers
`AccessDenied`, so the game's XWayland window is read directly instead.

Idle cost is about 1% of one core, dropping to 0.3% once the chat has been
quiet for a few passes. OCR only runs when the panel actually changed.

---

### What it does

The game's chat panel is read off the screen with OCR and translated into the
language you pick, in a window that stays on top. The **Compose** tab
translates what you want to say and puts it on the clipboard.

Speaker names, bracketed item links and the game's proper nouns (Alsius,
Syrtis, Ignis, the forts and castles) are left alone — a translated item name
matches nothing on the market.

### Requirements

- Python 3.10+
- Tesseract OCR with the language packs you need
- Linux on X11 or XWayland, or Windows

```bash
# Debian / Ubuntu
sudo apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa
```

### Install

```bash
git clone https://github.com/fatazity/regnum-translator.git
cd regnum-translator
python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
```

Windows: `py -m venv venv`, then
`venv\Scripts\python -m pip install -r requirements.txt`.

### Use

With the game running:

```bash
./run.sh            # Linux / macOS
run.bat             # Windows
```

First run needs two rectangles. Press **Re-select areas**:

1. **Green — the chat text.** Leave out the tab bar above it and the input line
   below it. Press the chat key (T) first so that line is visible.
2. **Yellow — the tab bar strip**, including its top and bottom edges. The
   bottom edge is what identifies the active tab.

The status bar then reports the match correlation; above 0.85 is healthy.

### Settings

Everything saves itself to `config.json` as you change it.

| Section | What it covers |
|---|---|
| Translation backends | Chain order, API keys, a test button per backend |
| Behaviour | Poll interval, source language, what to leave untranslated |
| OCR | Which Tesseract language pack to use |
| Glossary | Words that are never translated |

### Backends

Tried in order; anything unconfigured is skipped.

| Backend | Key | Quota |
|---|---|---|
| `google_free` | no | undocumented, throttles per IP (429) |
| `deepl` | yes | free tier, monthly character allowance |
| `google_cloud` | yes | first 500k characters a month free |
| `libretranslate` | your instance | whatever you host |
| `mymemory` | no | 5000 chars/day, 50000 with an email |

Every backend has a **test** button that sends one phrase and shows the answer,
so none of this has to be taken on trust.

### Limits

- Translations **cannot be sent back into the game** — there is no API. Your
  own text goes to the clipboard and you paste it.
- OCR is imperfect, especially at small font sizes or over bright scenery.
- Dragging another game window over the chat pauses reading until you move it.

### Troubleshooting

- **"chat panel not visible"** — something is covering it; reading resumes by
  itself. If nothing is on top and it persists, re-select the areas.
- **Nonsense lines** — the green rectangle includes the tab bar or the input
  line. Press the chat key (T) and select again.
- **"Google throttled"** — the free endpoint rate-limits per IP. The chain
  falls through and retries on its own; add an API key if it is constant.
- **Accents read wrong** — install that language's Tesseract pack and choose it
  under OCR (`spa+eng` rather than `eng`).

Design notes and the measurements behind the awkward parts are in
[CLAUDE.md](../CLAUDE.md).

---

## Credits

Idea from the OverWulf community: **Qanar** built the first translator (2024),
**Ben** added the OCR (2025). This is an independent implementation.
