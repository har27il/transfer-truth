#!/usr/bin/env python3
"""
Render the live transfer-rumour feed to docs/feed.html (editorial system, see DESIGN.md).

Reads clustered claims from the ingest store, computes each deal's probability via
ingest.meter, and renders a broadsheet front page: a front-page nameplate, the most
CONTESTED deal as a lede story, then "Agreed (here we go)", a cold "More deals" tail,
and a standings rail (credibility leaderboard + settled deals + explainer). The
credibility meter is the only colour on the page; colour is earned (cold = gray, red
only for denials). When the store is empty it falls back to a DEMO feed (real meter
math on placeholder rumours) and switches to live data once ingestion produces claims.

    python site/build_feed.py
"""
import csv
import html
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "site"))

import theme
import windows
from ground_truth import _TRUSTED_FLAGS
from ingest import store, cluster, meter, retro
from ingest.exclude import is_known_non_player
from outcome.detect import collapse_facts, display_club, window_for, WINDOW_BOUNDS

OUT = ROOT / "docs" / "feed.html"
DEALS = ROOT / "ground-truth" / "deals.csv"
STANDINGS = ROOT / "scoring" / "leaderboard.json"
# FALLBACK only: the rail's window now follows the calendar (active_window), the same
# calendar ingest.pipeline files claims by (outcome.detect.window_for). Used only if
# the calendar has run out; keep it equal to ingest.pipeline.DEFAULT_WINDOW.
ACTIVE_WINDOW = "2026-summer"
# Only show deals whose newest claim is within this many days (persisted ingest.db keeps
# accreting claims; this keeps the live feed current). ~1.5x the meter's 14-day half-life.
DISPLAY_MAX_AGE_DAYS = 21
_RESOLVED = ("completed", "collapsed")
# A historical deal (a retrospective story, never a live rumour -- see ingest.retro) is
# listed in the rail with its correction, but its key is NOT pulled from the live feed:
# the retrospective claims are already filtered claim by claim, so a genuinely new
# rumour about the same player must still show.
_HISTORICAL = retro.HISTORICAL

# Feed-specific CSS, scoped under .feed so nothing collides with the leaderboard page
# (which still defines its own .row/.lede). Lifted from the approved design preview.
PAGE_CSS = """
  .feed{max-width:var(--frame);margin:0 auto;padding:0 32px}
  /* nameplate */
  .feed .nameplate{text-align:center;padding:30px 0 0}
  .feed .rule{height:0;border-top:1px solid var(--ink)}
  .feed .rule.thin{border-top:1px solid var(--hair)}
  .feed .np-name{font-family:var(--serif);font-optical-sizing:auto;font-weight:900;
                 font-size:clamp(40px,7vw,80px);line-height:.96;letter-spacing:-.03em;margin:14px 0 6px}
  .feed .np-slogan{font-family:var(--serif);font-style:italic;font-weight:400;font-size:17px;
                   color:var(--muted);margin:0 0 14px}
  .feed .np-line{display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:10px;
                 font-size:11.5px;text-transform:uppercase;letter-spacing:.18em;color:var(--muted);padding:9px 0}
  .feed .np-line .sep{opacity:.4}
  /* staleness badge: ink-on-paper only (colour stays reserved for the meter). Shown
     when the last successful ingest is >24h old, so a dead pipeline can never
     present week-old rumours as live again (June 25 post-mortem). */
  .feed .np-line .stale{color:var(--ink);border:1.5px solid var(--ink);padding:2px 8px;font-weight:700}
  /* broadsheet grid */
  .feed .grid{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:0;margin-top:8px}
  .feed .rail{border-left:1px solid var(--hair);margin-left:40px;padding-left:40px}
  @media(max-width:900px){.feed .grid{grid-template-columns:1fr}
    .feed .rail{border-left:0;margin-left:0;padding-left:0;margin-top:24px;border-top:2px solid var(--ink);padding-top:8px}}
  /* lede story */
  .feed .lede{padding:34px 0 32px;border-bottom:1px solid var(--hair)}
  .feed .kicker{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.14em;color:var(--ink);
                margin:0 0 16px;display:flex;align-items:center;gap:10px}
  .feed .kicker::before{content:"";width:24px;height:2px;background:var(--contested)}
  .feed .lede h2{font-family:var(--serif);font-optical-sizing:auto;font-weight:600;
                 font-size:clamp(36px,6vw,68px);line-height:1.0;letter-spacing:-.025em;margin:0 0 16px}
  .feed .lede h2 .arr{color:var(--muted);font-weight:400}
  .feed .dek{font-size:18px;color:var(--muted);max-width:54ch;margin:0 0 26px;line-height:1.5}
  .feed .dek em{font-style:italic;color:var(--ink)}
  /* the meter: credibility gauge */
  .feed .meter{display:flex;align-items:center;gap:24px;max-width:600px;flex-wrap:wrap}
  .feed .readout{flex:none}
  .feed .readout .pct{display:block;font-weight:600;font-size:50px;letter-spacing:-.02em;line-height:.92;font-variant-numeric:tabular-nums}
  .feed .readout .pct s{font-size:19px;text-decoration:none;color:var(--muted);font-weight:500}
  .feed .readout .verdict{display:block;margin-top:6px;font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;color:var(--ink)}
  .feed .meter .col{flex:1;min-width:180px}
  .feed .meter .track{position:relative;height:9px;background:var(--hair);border-radius:2px;overflow:hidden}
  .feed .meter .track .t{position:absolute;top:0;bottom:0;width:1px;background:color-mix(in srgb,var(--paper) 55%,var(--hair))}
  .feed .meter .fill{height:100%;border-radius:2px;position:relative;z-index:1}
  .feed .scale{display:flex;justify-content:space-between;margin-top:8px;font-size:11px;
               text-transform:uppercase;letter-spacing:.08em;color:var(--muted)}
  .feed .sources{margin-top:22px;display:flex;flex-wrap:wrap;gap:8px 20px;font-size:13.5px;color:var(--muted)}
  .feed .sources b{color:var(--ink);font-weight:600}
  /* section heads + data rows */
  .feed .sec{display:flex;align-items:baseline;justify-content:space-between;margin:32px 0 2px;
             padding-bottom:8px;border-bottom:1.5px solid var(--ink)}
  .feed .sec h2{font-size:13px;font-weight:700;text-transform:uppercase;letter-spacing:.1em;margin:0}
  .feed .sec .count{font-size:12.5px;color:var(--muted)}
  .feed .row{display:grid;grid-template-columns:1fr auto auto;align-items:center;gap:18px;
             padding:14px 0;border-bottom:1px solid var(--hair)}
  .feed .row .deal{font-size:17px;font-weight:500}
  .feed .row .deal .arr{color:var(--muted);margin:0 7px}
  .feed .row .deal .stage{display:block;font-size:12px;color:var(--muted);margin-top:3px;text-transform:uppercase;letter-spacing:.05em}
  .feed .row .minimeter{width:130px;height:6px;background:var(--hair);border-radius:2px;overflow:hidden}
  .feed .row .minimeter .fill{height:100%;border-radius:2px}
  .feed .row .num{font-weight:600;font-size:18px;min-width:54px;text-align:right;font-variant-numeric:tabular-nums}
  .feed .row.cold .deal,.feed .row.cold .num{color:var(--muted)}
  /* rail */
  .feed .railsec{margin-bottom:32px}
  .feed .railhead{font-family:var(--serif);font-weight:700;font-size:21px;margin:0 0 3px;letter-spacing:-.01em}
  .feed .railsub{font-size:12.5px;color:var(--muted);margin:0 0 14px}
  .feed .stand{display:grid;grid-template-columns:18px 1fr auto;gap:12px;align-items:baseline;
               padding:11px 0;border-bottom:1px solid var(--hair);font-size:15px}
  .feed .stand .rk{color:var(--muted);font-variant-numeric:tabular-nums;font-size:13px}
  .feed .stand .who{font-weight:500}
  .feed .stand .who s{display:block;text-decoration:none;color:var(--muted);font-size:12px;margin-top:1px}
  .feed .stand .sc{font-weight:600;font-variant-numeric:tabular-nums;color:var(--likely)}
  .feed .doneitem{display:flex;justify-content:space-between;align-items:baseline;gap:4px 12px;
                  flex-wrap:wrap;padding:10px 0;border-bottom:1px solid var(--hair);font-size:14.5px}
  /* The done-rail sub-line can now run to "joined Brighton & Hove Albion instead",
     ~3x the label it replaced, and the rail is 340px on desktop / full-width under
     900px. Let the badge drop to its own line rather than squeezing the name;
     min-width:0 stops the flex item refusing to shrink. */
  .feed .doneitem .dn{min-width:0;flex:1 1 auto}
  .feed .tick{color:var(--likely);font-weight:600}
  .feed .stayed{color:var(--denied);font-weight:600;font-size:13px;text-transform:uppercase;letter-spacing:.05em}
  /* historical = a correction (an old story resurfaced), not a verdict: ink, never a meter hue */
  .feed .hist{color:var(--ink);font-weight:600;font-size:13px;text-transform:uppercase;letter-spacing:.05em;white-space:nowrap}
  .feed .explain{background:var(--surface);border:1px solid var(--hair);border-radius:10px;padding:16px 18px;
                 font-size:13.5px;color:var(--muted);line-height:1.6}
  .feed .explain b{color:var(--ink)}
  .feed .foot{margin-top:42px}
  @media(max-width:420px){.feed .row .minimeter{display:none}}
  /* dark mode — feed page only (leaderboard keeps its light styling until its redesign) */
  body[data-theme="dark"]{--paper:#141210;--ink:#F2EEE4;--muted:#A99F8B;--hair:#2E2A24;--surface:#1B1814;
                          --denied:#E0675A;--contested:#E0AE5A;--likely:#4FB07E;}
"""

EXPLAINER = ('<div class="explain"><b>How the meter works.</b> Each rumour&rsquo;s probability is a '
             'reliability-weighted, recency-decayed average of every source&rsquo;s claim, plus a '
             'corroboration boost when independent outlets agree. A denial from a trusted name drags it down.</div>')

# Illustrative deals for the empty state — rendered through the SAME meter math.
_DEMO = [
    ("Alexander Isak", "Liverpool", "Newcastle United",
     [(0.99, "Fabrizio Romano", "2025-09-01", "here_we_go"),
      (0.99, "Sky Sports", "2025-09-01", "official"),
      (0.80, "David Ornstein", "2025-08-30", "agreement")]),
    ("Marc Guehi", "Liverpool", "Crystal Palace",
     [(0.99, "Fabrizio Romano", "2025-09-01", "here_we_go"),
      (0.02, "David Ornstein", "2025-09-01", "denied"),
      (0.35, "BBC Sport", "2025-08-30", "talks")]),
    ("Nick Woltemade", "Newcastle United", "VfB Stuttgart",
     [(0.80, "Sky Sports", "2025-08-29", "agreement"),
      (0.60, "Florian Plettenberg", "2025-08-28", "advanced")]),
    ("Marcus Rashford", "Barcelona", "Manchester United",
     [(0.15, "Goal", "2025-08-20", "rumour_link"),
      (0.15, "Football Espana", "2025-08-22", "interest")]),
]


def _demo_meters():
    conn = store.connect(":memory:")
    for player, to, frm, claims in _DEMO:
        key = cluster.deal_key(player, "2025-summer")
        for i, (p, src, d, stage) in enumerate(claims):
            url = f"demo://{player}/{i}"
            store.add_post(conn, {"url": url, "source": src, "title": "", "summary": ""})
            store.add_claim(conn, {"post_url": url, "deal_key": key, "player": player,
                                   "from_club": frm, "to_club": to, "stage": stage, "implied_p": p,
                                   "source_name": src, "source_identifiable": 1,
                                   "direction_confidence": 0.9, "fee_eur": None, "claim_date": d})
    return meter.meters(conn, today=date(2025, 9, 1))


def load_resolved(path=DEALS, window=ACTIVE_WINDOW, alias=None):
    """Read settled deals for the active window from the outcome ledger (deals.csv).

    Returns (resolved_keys, done_rows): keys to PULL OUT of the live feed (a deal that
    already happened/collapsed stops showing as a live rumour), and the settled rows
    themselves (newest first) for the rail. deals.csv is authoritative and survives a
    rumour aging out of the RSS, so a confirmed deal stays on the page. A historical row
    joins the rail but never resolved_keys (see _HISTORICAL).

    alias: the SAME {raw_key: canonical_key} map passed to meter.meters. Both sides of
    this join must canonicalize identically or a settled deal keeps rendering as a live
    rumour. While a split pair still has two ledger rows, they collapse to one canonical
    key here, so the rail shows the deal once instead of twice."""
    alias = alias or {}
    resolved_keys, by_key = set(), {}
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if (r.get("window") or "").strip() != window:
                    continue
                outcome = (r.get("outcome") or "").strip().lower()
                if outcome not in _RESOLVED and outcome != _HISTORICAL:
                    continue
                # Only a HUMAN-verified correction earns a rail slot: machine relabels
                # sort to the top by date and would push real results off the 6-slot rail.
                if outcome == _HISTORICAL and \
                        (r.get("verified") or "").strip().lower() not in _TRUSTED_FLAGS:
                    continue
                raw = cluster.deal_key(r["player"], window)
                key = alias.get(raw, raw)
                if outcome in _RESOLVED:
                    resolved_keys.add(key)
                # Two ledger rows can map to one canonical key until the merge lands.
                # Prefer the hand-curated row, then the most recently resolved one.
                prev = by_key.get(key)
                if prev is None or _done_rank(r) > _done_rank(prev):
                    by_key[key] = r
    except FileNotFoundError:
        return set(), []
    done = sorted(by_key.values(), key=lambda r: (r.get("outcome_date") or ""), reverse=True)
    return resolved_keys, done


def _done_rank(row):
    """Which of two ledger rows for the same deal to believe: curated beats auto,
    then the newer resolution."""
    curated = (row.get("verified") or "").strip().lower() in ("yes", "y", "true")
    return (curated, (row.get("outcome_date") or ""))


def load_standings(path=STANDINGS, top=5):
    """Top reporters from the scoring leaderboard, for the feed's standings rail.
    Independent of ingest.db, so it shows even when the live feed is in demo mode."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []
    return d.get("leaderboard", [])[:top]


def _hue(m, tier):
    """Bar + number colour. Colour is EARNED (see DESIGN.md): agreed -> green,
    contested -> amber, a real denial -> red, every quiet/cold rumour -> muted gray."""
    if tier == "agreed":
        return "var(--likely)"
    c = m.get("color")
    if c == "green":
        return "var(--likely)"
    if c == "yellow":
        return "var(--contested)"
    return "var(--denied)" if m.get("label") == "Denied" else "var(--muted)"


def _dek(m):
    """A one-line editorial dek composed from the deal's own signals."""
    n = m.get("n_sources", 0)
    label = m.get("label")
    if label == "Contested":
        return f"Sources are split &mdash; {n} outlets reporting, no consensus yet."
    if label == "Denied":
        return "A trusted source has knocked this back. The meter reflects the doubt."
    if label == "Likely":
        return f"{n} sources lean yes; the meter rises as reliable names corroborate."
    return f"Early days &mdash; {n} source(s) so far, nothing settled."


def _lead(m, reliability):
    """The most-contested live deal, rendered as the lede story with a gauge meter."""
    hue = _hue(m, "live")
    player = html.escape(m.get("player") or "Unknown")
    to_club = html.escape(m.get("to_club") or "?")
    pct = m["percent"]
    verdict = html.escape(m.get("label") or "")
    kicker = "Today&rsquo;s most contested" if m.get("spread", 0.0) > 0.4 else "Leading the feed"
    # A source can be in the live feed's claims before it has any resolved claims in
    # scoring/leaderboard.json (e.g. a journalist named on their very first rumour this
    # window). Bare name with nothing after it reads as broken; say plainly it's unscored
    # rather than silently omitting the number.
    chips = "".join(
        f'<span><b>{html.escape(s)}</b>'
        + (f' {round(reliability[s]*100)}%' if s in reliability else " &middot; not yet scored")
        + "</span>" for s in m.get("sources", []))
    return f"""<section class="lede">
        <p class="kicker">{kicker}</p>
        <h2><span>{player}</span> <span class="arr">&rarr;</span> {to_club}</h2>
        <p class="dek">{_dek(m)}</p>
        <div class="meter">
          <div class="readout"><span class="pct" style="color:{hue}">{pct}<s>%</s></span>
            <span class="verdict">{verdict}</span></div>
          <div class="col">
            <div class="track"><span class="t" style="left:25%"></span><span class="t" style="left:50%"></span><span class="t" style="left:75%"></span>
              <div class="fill" style="width:{max(3, pct)}%;background:{hue}"></div></div>
            <div class="scale"><span>Denied</span><span>Coin-flip</span><span>Done</span></div>
          </div>
        </div>
        <div class="sources">{chips}</div>
      </section>"""


def _empty_lead(now=None):
    """Between windows this is the page's PRIMARY view, not an edge case — for ~4
    months a year there is legitimately nothing to contest. Say why, so an empty
    feed reads as the market being shut rather than the pipeline being broken."""
    st = windows.state(now)
    if st.phase == "closed":
        reopen = (f' It reopens in {st.days_until} {"day" if st.days_until == 1 else "days"}.'
                  if st.next_open else "")
        return ('<section class="lede"><p class="kicker">Between windows</p>'
                '<h2>The transfer window is shut</h2>'
                '<p class="dek">No club can register a signing right now, so there is nothing '
                f'live to contest. Settled deals and the standings are in the rail.{reopen}'
                '</p></section>')
    return ('<section class="lede"><p class="kicker">All quiet</p>'
            '<h2>No contested deals right now</h2>'
            '<p class="dek">The window has gone quiet. Agreed and settled deals are in the rail; '
            'fresh rumours surface here as reliable reporters file them.</p></section>')


def _row(m, tier):
    hue = _hue(m, tier)
    cold = (hue == "var(--muted)")
    player = html.escape(m.get("player") or "Unknown")
    to_club = html.escape(m.get("to_club") or "?")
    stage = html.escape((m.get("latest_stage") or "").replace("_", " "))
    pct = m["percent"]
    return (f'<div class="row{" cold" if cold else ""}">'
            f'<div class="deal">{player} <span class="arr">&rarr;</span> {to_club}'
            f'<span class="stage">{stage}</span></div>'
            f'<div class="minimeter"><div class="fill" style="width:{max(3, pct)}%;background:{hue}"></div></div>'
            f'<div class="num" style="color:{hue}">{pct}%</div></div>')


def _section(title, count, rows, tier):
    cards = "".join(_row(m, tier) for m in rows)
    return f'<div class="sec"><h2>{title}</h2><span class="count">{count}</span></div>{cards}'


COOLING_CAP = 8   # page-weight cap on how many cooling-off rows render


def _cooling_section(rows, cap=COOLING_CAP):
    """Deals that have gone QUIET (no new claim in FRESH_DAYS) but haven't aged out of the
    window yet: demoted below the live feed, rendered muted, tagged with how long they've
    been silent. Kept (not dropped) so a deal that goes quiet for a few days isn't lost --
    a single new claim re-promotes it into the live feed on the next build.

    Only the first `cap` (busiest/least-stale, per the caller's sort) render -- the
    nameplate's own "N cooling" stat counts the FULL list, so when the two would
    otherwise disagree the section label says so explicitly ("8 of 48 shown") instead
    of silently truncating and leaving the header stat looking wrong.

    A deal held UNDER REVIEW (flag_for_review) always renders, cap or no cap: the flag
    downgrades a deal to this tail, it must never hide it. The cap trims the rest."""
    held = sum(1 for m in rows if m.get("review"))
    room = max(0, cap - held)
    shown = []
    for m in rows:
        if m.get("review"):
            shown.append(m)
        elif room:
            shown.append(m)
            room -= 1
    items = ""
    for m in shown:
        player = html.escape(m.get("player") or "Unknown")
        to_club = html.escape(m.get("to_club") or "?")
        dq = m.get("days_quiet")
        ago = ("under review" if m.get("review")
               else f"quiet {dq}d" if dq is not None else "undated")
        stage = html.escape((m.get("latest_stage") or "").replace("_", " "))
        pct = m["percent"]
        items += (f'<div class="row cold"><div class="deal">{player} '
                  f'<span class="arr">&rarr;</span> {to_club}'
                  f'<span class="stage">{stage} &middot; {ago}</span></div>'
                  f'<div class="minimeter"><div class="fill" style="width:{max(3, pct)}%;'
                  f'background:var(--muted)"></div></div>'
                  f'<div class="num" style="color:var(--muted)">{pct}%</div></div>')
    base = f"no movement in {meter.FRESH_DAYS}+ days"
    if held:
        base += f" &middot; {held} under review"
    count_label = f"{len(shown)} of {len(rows)} shown &middot; {base}" if len(rows) > len(shown) else base
    return (f'<div class="sec"><h2>Cooling off</h2>'
            f'<span class="count">{count_label}</span></div>{items}')


def _standings_html(rows):
    if not rows:
        return ""
    items = "".join(
        f'<div class="stand"><span class="rk">{i}</span>'
        f'<span class="who">{html.escape(r["source"])}<s>{r.get("n_claims", 0)} calls</s></span>'
        f'<span class="sc">{round(r["score"])}%</span></div>'
        for i, r in enumerate(rows, 1))
    return ('<div class="railsec"><h3 class="railhead">Credibility standings</h3>'
            '<p class="railsub">Top reporters this window, by how often their calls come true.</p>'
            f'{items}</div>')


def _done_rail(done_rows):
    if not done_rows:
        return ""
    items = ""
    for r in done_rows[:6]:
        player = html.escape(r.get("player") or "Unknown")
        outcome = (r.get("outcome") or "").strip().lower()
        if outcome == "completed":
            sub = f'&rarr; {html.escape(r.get("to_club") or "")}'
            badge = '<span class="tick">Done &check;</span>'
        elif outcome == _HISTORICAL:
            # A correction, not a result: an old story resurfaced as a rumour (deal 458,
            # Mbappé -> Liverpool). A hand-verified note says what actually happened; a
            # machine note is audit text and never page copy.
            curated = (r.get("verified") or "").strip().lower() in _TRUSTED_FLAGS
            note = (r.get("notes") or "").strip()
            sub = html.escape(note) if curated and note else "old story, not a live rumour"
            badge = '<span class="hist">Not live</span>'
        else:
            # "collapsed" means THIS rumour did not happen -- it does NOT mean the
            # player stayed. Every machine-written collapse in the ledger is a
            # joined-somewhere-else verdict (28 of 28, measured 2026-08-07), so the
            # old "stayed put" contradicted the row's own notes on screen: deal 124
            # read "Yan Diomande stayed put" while its evidence said he signed for
            # Real Madrid. Name the club he actually joined; fall back to a claim we
            # can always support when the reason is a curated free-text note.
            joined, _rumoured = collapse_facts(r.get("notes"))
            sub = (f"joined {html.escape(display_club(joined))} instead" if joined
                   else "move didn&rsquo;t happen")
            badge = '<span class="stayed">Move off</span>'
        items += (f'<div class="doneitem"><span class="dn">{player} '
                  f'<span style="color:var(--muted)">{sub}</span></span>{badge}</div>')
    return ('<div class="railsec"><h3 class="railhead">Done &amp; dusted</h3>'
            f'<p class="railsub">Settled this window.</p>{items}</div>')


# Sized to the CRON, not to a gut feeling: a badge that fires on a healthy site is the same
# trust failure as one that never fires. Between windows the pipeline runs Mon+Thu, so 120h
# clears the 4-day gap; while a window is open it runs three times a day, so 48h survives a
# day of dropped runs. If the cron cadence changes, change these with it.
STALE_AFTER_HOURS = 120
STALE_AFTER_HOURS_OPEN = 48


def stale_after(now=None):
    return STALE_AFTER_HOURS_OPEN if windows.state(now).phase == "open" else STALE_AFTER_HOURS


def data_freshness(conn, now=None):
    """(as_of_label, stale_hours) from the pipeline's last healthy-run stamp.

    Returns (None, None) when no stamp exists (pre-upgrade DB / demo). Visitors
    see the truth either way: a fresh 'data as of' line, or a stale badge when
    the pipeline hasn't succeeded for over stale_after() hours."""
    raw = store.get_meta(conn, store.LAST_INGEST_KEY)
    if not raw:
        return None, None
    try:
        as_of = datetime.fromisoformat(raw)
    except ValueError:
        return None, None
    if as_of.tzinfo is None:
        as_of = as_of.replace(tzinfo=timezone.utc)
    as_of = as_of.astimezone(timezone.utc)
    now = now or datetime.now(timezone.utc)
    age_h = (now - as_of).total_seconds() / 3600
    return as_of.strftime("%d %b %H:%M") + " UTC", age_h


def active_window(today=None):
    """The window the rail's "settled this window" covers: the one in progress, else the
    one that most recently closed. Follows the calendar (outcome.detect.WINDOW_BOUNDS),
    so 1 January needs no hand-flip (TODOS 0d). None before the calendar starts."""
    today = today or date.today()
    best = None
    for key, (opens, _closes) in sorted(WINDOW_BOUNDS.items(), key=lambda kv: kv[1][0]):
        if opens <= today:
            best = key
    return best


def live_windows(today=None):
    """Every window whose deals can be live on the page today: the rail's window, plus the
    one new claims are filed under (outcome.detect.window_for). From 2 October those
    differ -- claims go to January while the rail still shows the summer -- and a winter
    deal settled in November must still leave the live feed."""
    today = today or date.today()
    return {w for w in (active_window(today), window_for(today)) if w}


def settled_windows(today=None):
    """live_windows, plus those of the oldest claim still on display: on 2 January a
    December claim is still shown, so a deal settled in the summer window must stay out."""
    today = today or date.today()
    return live_windows(today) | live_windows(today - timedelta(days=DISPLAY_MAX_AGE_DAYS))


def live_claim_filter(conn, today=None, texts=None):
    """Claim predicate for meter.meters: False for a claim whose source post is a
    retrospective story (ingest.retro). Applied at READ time because such a claim may
    already sit in the cached ingest.db -- the Mbappé claim that led the feed did -- and
    backfill only re-reads posts that produced no claim, so nothing else would clear it."""
    texts = store.post_texts(conn) if texts is None else texts
    # Judged as of the claim's own date (retro.day); `today` only covers undated claims.
    return lambda c: not retro.is_retrospective(texts.get(c.get("post_url"), ""),
                                                retro.day(c.get("claim_date")) or today)


def flag_for_review(rows, current_clubs, today=None, texts=None):
    """Set m["review"] on each meter row whose reporting contradicts the player's verified
    current club with no fresh, forward-looking source to back it (retro.needs_review).

    The flag ONLY moves the deal to the cooling tail as "under review" (split_fresh +
    _cooling_section): it is never dropped, hidden, or written back to the ledger."""
    for m in rows:
        club = current_clubs.get(cluster.normalize_name(m.get("player")))
        m["review"] = retro.needs_review(m.get("claims") or [], club, today, texts)
    return rows


def split_fresh(rows):
    """(fresh, quiet): the prominent feed vs the cooling tail.

    Freshness gate: build the prominent feed from deals with MOTION in the last
    FRESH_DAYS only. A deal that's gone quiet (no new claim 3-21 days) demotes into the
    cooling tail and pops back the moment a source files again -- so a stuck 'agreement'
    like Éderson can't hold the lede forever. If a quiet spell leaves nothing fresh, fall
    back to the quiet deals so the page never goes blank.

    A deal flagged for review is always in the tail, never fresh -- not even through that
    fallback, which would otherwise hand the lede to the one deal we couldn't vouch for."""
    held = [m for m in rows if m.get("review")]
    rest = [m for m in rows if not m.get("review")]
    fresh = [m for m in rest if not meter.is_quiet(m)]
    quiet = [m for m in rest if meter.is_quiet(m)]
    if not fresh:
        fresh, quiet = quiet, []
    return fresh, quiet + held


def _ledger_rows(path=DEALS):
    try:
        with open(path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return []


def load_live(conn, today):
    """(rows, done_rows): every live deal's meter after all the feed's
    filters, plus the settled deals for the rail. Shared with site/build_data.py so the two
    can never disagree about what is live. rows is None when the store holds nothing to show
    (the caller decides what an empty store means; the feed falls back to its demo)."""
    # ONE alias map, shared by both sides of the resolved-deal join below. Building it
    # twice would risk two different maps and a settled deal rendering as a live rumour.
    alias = cluster.alias_map_for(conn)
    # Retrospective stories ("I was close to joining Liverpool in 2016") are dropped
    # claim by claim BEFORE the meter runs -- including ones cached in ingest.db before
    # the pipeline filter existed. That is what took Mbappé -> Liverpool off the lede.
    texts = store.post_texts(conn)
    rows = meter.meters(conn, today=today, max_age_days=DISPLAY_MAX_AGE_DAYS, alias=alias,
                        claim_filter=live_claim_filter(conn, today, texts))
    # The live feed reads clusters straight from the store, so a confirmed non-player
    # cached before the ingest filter existed (e.g. Derek McInnes) would still surface
    # here even though bridge keeps him out of deals.csv. Drop denylisted names so the
    # feed and the deal ledger agree.
    rows = [m for m in rows if not is_known_non_player(m.get("player"))]
    if not rows:
        return None, []

    # Pull settled deals out of the live feed (they live in the rail's Done section instead).
    rail_window = active_window(today) or ACTIVE_WINDOW
    resolved_keys, done_rows = load_resolved(DEALS, window=rail_window, alias=alias)
    for w in settled_windows(today) - {rail_window}:   # settled in the OTHER live window: leaves too
        resolved_keys |= load_resolved(DEALS, window=w, alias=alias)[0]
    rows = [m for m in rows if m.get("deal_key") not in resolved_keys]

    # Sanity check: reporting that contradicts a player's VERIFIED current club (deals.csv
    # YES completions) with no fresh, consistent source is held "under review" in the
    # cooling tail instead of being published as live. Display-only: nothing is written.
    flag_for_review(rows, retro.verified_current_clubs(_ledger_rows(DEALS)), today, texts)
    return rows, done_rows


def main():
    reliability, _ = meter.load_reliability()
    conn = store.connect()
    today = date.today()
    rows, done_rows = load_live(conn, today)
    is_demo = rows is None
    if is_demo:
        rows = _demo_meters()
    fresh, quiet = split_fresh(rows)

    # Split near-certainties (Agreed) from everything still in play (live), then pick the
    # hero from LIVE only so a 99%-everyone-agrees deal can't win "most contested".
    agreed_rows, live_rows = [], []
    for m in fresh:
        (agreed_rows if meter.classify_tier(m) == "agreed" else live_rows).append(m)
    # "Most talked about" ordering: buzz (distinct sources reporting it now, then recent
    # claim volume), probability as the final tiebreak -- so a busy news day reshuffles
    # the feed and it feels fresh daily. The hero stays the most CONTESTED fresh deal
    # (the site's editorial hook), just drawn from the active set.
    _buzz = lambda m: (m.get("buzz", (0, 0)), m.get("probability", 0.0))
    hero = max(live_rows, key=lambda m: (m.get("spread", 0.0), m.get("uncertainty", 0.0))) if live_rows else None
    more_rows = sorted((m for m in live_rows if m is not hero), key=_buzz, reverse=True)
    agreed_rows.sort(key=_buzz, reverse=True)
    quiet.sort(key=lambda m: m.get("days_quiet") or 0)   # least-stale first

    lead_html = _lead(hero, reliability) if hero else _empty_lead()
    agreed_html = _section("Agreed &mdash; here we go", f"{len(agreed_rows)} pending official",
                           agreed_rows, "agreed") if agreed_rows else ""
    more_html = _section("More deals", "Most talked about", more_rows, "live") if more_rows else ""
    cooling_html = _cooling_section(quiet) if quiet else ""
    standings_html = _standings_html(load_standings())
    done_html = _done_rail(done_rows)

    datestr = f"{today.strftime('%a')} {today.day} {today.strftime('%B %Y')}"
    # Edition marker tells the truth: the green live-dot only when the pipeline
    # actually succeeded recently; otherwise a plain ink STALE badge (never let a
    # dead cron present old rumours as live — that's how June 25 hurt trust).
    as_of, age_h = (None, None) if is_demo else data_freshness(conn)
    if age_h is not None and age_h > stale_after():
        edition = f'<span class="stale">Stale &mdash; data {int(age_h // 24)}d {int(age_h % 24)}h old</span>'
    else:
        edition = '<span><span class="livedot"></span>Live edition</span>'
    asof_html = (f'<span class="sep">&middot;</span><span>data as of {as_of}</span>'
                 if as_of else "")
    nameplate = (f'<div class="nameplate"><div class="rule"></div>'
                 f'<h1 class="np-name">Transfer&nbsp;Truth</h1>'
                 f'<p class="np-slogan">The credibility desk for football transfers</p>'
                 f'<div class="rule thin"></div>'
                 f'<div class="np-line">{edition}'
                 f'<span class="sep">&middot;</span><span>{datestr}</span>'
                 f'{asof_html}'
                 f'<span class="sep">&middot;</span><span id="tt-window">{windows.dateline()}</span>'
                 f'<span class="sep">&middot;</span><span>{len(live_rows)} contested &middot; {len(agreed_rows)} agreed'
                 f'{f" &middot; {len(quiet)} cooling" if quiet else ""}</span>'
                 f'</div><div class="rule"></div></div>')

    banner = ('<div class="banner">Showing <b>demo data</b> &mdash; live ingestion isn&rsquo;t running yet '
              '(needs an NVIDIA_API_KEY). Numbers are real meter output on placeholder rumours; the feed '
              'switches to live data automatically once ingestion produces claims.</div>') if is_demo else ""

    toggle = ('<button class="toggle" type="button" onclick="ttTheme()" '
              'aria-label="Toggle dark mode">&#9681;</button>')
    # UTC-explicit: stamp the zone so the footer never reads an hour "off" against a
    # local clock (the build runs on a UTC runner; this also stays correct for any
    # local rebuild in a non-UTC timezone).
    gen = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    foot = (f'<p class="foot">Reliability-weighted, recency-decayed. The meter is the only colour on the page. '
            f'Static file, rebuilt daily while a transfer window is open. Generated {gen} UTC.</p>')

    page = f"""{theme.head("Transfer Truth — Live Rumour Feed", PAGE_CSS)}
<body>
  {theme.header("feed", trailing=toggle)}
  <div class="feed">
    {nameplate}
    {banner}
    <div class="grid">
      <main>
        {lead_html}
        {agreed_html}
        {more_html}
        {cooling_html}
      </main>
      <aside class="rail">
        {standings_html}
        {done_html}
        {EXPLAINER}
      </aside>
    </div>
    {foot}
  </div>
  <script>function ttTheme(){{var b=document.body;b.setAttribute('data-theme',b.getAttribute('data-theme')==='dark'?'':'dark');}}</script>
  {windows.countdown_js()}
</body></html>"""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page, encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)}  ({len(live_rows)} live + {len(agreed_rows)} agreed"
          f"{', DEMO' if is_demo else ''})")


if __name__ == "__main__":
    main()
