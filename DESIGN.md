# Design System: Transfer Truth

> Source of truth for everything in `web/` (the new design, served by Cloudflare). Read it before
> changing how anything looks. Don't deviate without Harshil's explicit approval.
> Approved 28 December 2026 as "design A". The old design (`docs/`, `site/theme.py`) is frozen and
> will be deleted after go-live; its rules are in this file's git history.

## The one idea
**A sports front page about people, with one honest number on each.** Big real photos, quiet type,
square edges, and the chance of a move stated plainly. Nothing decorative.

## Who it is for
Football fans in a transfer window who are tired of "99% done" and want to know what to believe.

## Type
- **Schibsted Grotesk** for everything: 400 text, 500 headings and labels. Bold is never heavier than 500.
- **League Gothic**, capitals, only for the wordmark and the name on a tile with no photo.
- Loaded from Google Fonts, fallback Arial. Body 17px/1.5, small text 15px, nothing smaller.
- Headings are fluid (`clamp`), tight (`letter-spacing` about -.03em), balanced. Sentence case always.
- Numbers use `tabular-nums`.

## Colour (tokens in `web/style.css`)
| Token | Value | Use |
|---|---|---|
| `--ink` | `#0f1115` | text, dark sections |
| white | `#fff` | page |
| `--soft` | `#f5f5f6` | quiet bands (your club, quick calls) |
| `--grey` / `--dim` | `#5f636b` / `#a9adb6` | second-line text on white / on ink |
| `--line` / `--dl` | `#e3e4e7` / `#2c3038` | hairlines on white / the meter's track |
| `--act` | `#d9341a` | the main button, your pressed call, the meter, a call that failed |
| green | `#0b8a4a` | a good record, a right answer |
| `--focus` | `#1f5eff` | keyboard focus only |

Red marks what you can press, how likely a move is, and what went wrong. Nothing else gets colour:
the photos bring it. There is no dark mode.

## Layout
- Content up to 1440px, side padding `clamp(18px, 3.6vw, 56px)`.
- **Square corners, no shadows, no gradients, no badges or pills, no text on photos.** Hairlines and space divide things.
- Dark full-width sections are for stories only: the lead, one club's list, one finished deal, the next story.
- A player's page is a scrolling story: the photo and meter stay, the words move past, one step per report.

## Photos
- Real photos from Wikimedia Commons, cropped 4:5 (`web/p/`) and 120px square (`web/f/`), each with
  photographer and licence in `web/photos.js`. A photo without a credit does not ship.
- No photo: the dark tile with the surname. Never a silhouette, a stock picture or a generated face.
- A name that several players share needs a club in `photos.js`, so nobody gets a stranger's face.

## Words
- Short, plain sentences. Say who reported it and when. Quote the headline; don't sell it.
- Every number says what it is: "Our number today", or "What this report counts as".
- The chance shown is the site's own (`ingest/meter.py`), never a number worked out in the page.
- No bookmaker odds. Hand-written stories only for finished deals, each line linked to its report.

## Every screen (required)
- Test 360, 414, 768, 1180 and 1440px. Never "just stacked": on phones the photo leads, the lead
  stories become a swipe row, and the story photo stays pinned on top.
- Anything you press is at least 44px. Nothing depends on hover. No sideways scroll.
- Text contrast meets WCAG AA. Focus is always visible.

## Motion
Only the meter filling and the story photo. `prefers-reduced-motion` turns it off.

## Decisions
| Date | Decision | Why |
|------|----------|-----|
| 2026-06-17 | Mobile is a hard requirement | Harshil's instruction. Still stands. |
| 2026-12-28 | Design A replaces the paper-and-serif look | Harshil chose it over designs B and C: real players, quiet type, no "AI look". |
| 2026-12-28 | Live stories come from the reports; no bookmaker odds | They must stay true every day without anyone rewriting them. |
