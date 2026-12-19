# Regnum Chat Translator — working notes

OCR overlay that reads the Champions of Regnum chat panel and translates it.
Screen reading only: no memory access, no packet handling, no game files touched.

## Environment

- Always use `venv/bin/python` and `venv/bin/pip`. A bare `python3` misses every
  dependency, and a hook in this repo blocks it.
- `run.sh` (Linux/macOS) and `run.bat` (Windows) are the entry points.
- Keep `venv` small. `argostranslate` was tried and removed: it pulls `stanza`,
  which pulls PyTorch and the CUDA runtime, and the venv went from 112 MB to
  6 GB for an offline backend nobody asked to be that expensive.

## Do not break the user's calibration

`config.json` and `tabbar_template.png` are the user's own state, produced
by dragging rectangles over a live game. They have been destroyed twice by
careless maintenance:

- A cleanup step ran `rm -f config.json tabbar_template.png` to regenerate
  defaults.
- A throwaway test wrote to the real `TEMPLATE_PATH` and deleted it afterwards.

Test scripts must write templates to a scratch path, never `TEMPLATE_PATH`. Do
not delete or rewrite those files to "start clean" without asking first.

## Testing

There is no test suite; verification is empirical against the running game.

- `./run.sh --selftest` prints capture backend, anchor correlation, tab
  segmentation, the active tab, OCR output and a sample translation. This is
  the main check and it needs the game running.
- GUI smoke test: `timeout 7 ./venv/bin/python regnum_translator.py`. Exit code
  124 means it survived; anything else is a crash.
- Offline checks use frames saved under the scratchpad. Prefer them for logic
  changes so the game does not have to be running.
- When changing anchoring, dedupe or line handling, re-run the saved frames as
  a regression: several of them capture layouts that previously broke things
  (tab-bar scrolled, panel resized, private tab open).

## Things that were measured, not assumed

Re-measure before contradicting any of these.

- **mss returns a black frame** under GNOME Wayland, and the GNOME screenshot
  D-Bus answers `AccessDenied`. The working path is XGetImage on the game's
  XWayland window, which also makes coordinates window-relative.
- **The chat panel is anchored at its bottom.** Resizing moves the top edge
  only, so the stored region keeps a fixed bottom and recomputes its height.
- **Anchor on the gutter, not the tab bar.** Opening a private conversation
  re-lays-out and scrolls the bar — "Warmaster" arrives clipped to "ster" — and
  tab-bar templates then score 0.29-0.39 *and land in the wrong place*. The
  scroll-button gutter scores 0.89-0.98 across layouts.
- **Match on horizontal gradients, not raw pixels.** Raw matching memorises
  which tab was selected; switching tabs dropped correlation from 0.96 to 0.39.
- **The active tab is the one without a bottom divider.** Not the brightest
  (the panel is translucent, so the scenery wins) and not the white-labelled
  one (white means unread).
- **Speaker names render at 255, message bodies at 187.** A wrapped
  continuation line therefore has no white at all.
- **The in-game input line is cyan**, saturation 0.81 against 0.00 for chat,
  which is how your own half-typed words are kept out.
- **Hashing the raw crop never matches** — the panel is translucent and the
  scene moves behind it. Hash the binarised image instead.
- **`cl_enable_chat_log = 1` writes nothing.** Checked while running and after
  exit, across the whole home directory. The OCR route is the only route.

## Translation backends

A chain, tried in order, skipping anything unconfigured or backing off.
Verification status differs and should be stated honestly:

| Backend | Verified |
|---|---|
| `google_free` | Live, many times. Also observed returning 429 |
| `mymemory` | Live |
| `deepl` | Request path only, with a fake key (403 "invalid key") |
| `google_cloud` | Request path only, with a fake key (400) |
| `libretranslate` | Not verified; the public instance is behind Cloudflare |

The settings page has a per-backend test button so a user can check a key
without trusting any of this.

## Style

- Comments explain why, especially where a simpler approach was tried and
  failed — most of the non-obvious code exists because of a measurement.
- UI strings live in `STRINGS`; all five languages must stay complete.
- Config keys are the labels in the settings page, so README, `config.json`
  and the UI all use one name.
