#!/usr/bin/env python3
"""Write web/data.js: everything the new pages show, as one script (`const DATA = {...}`).

    python site/build_data.py

Live rumours come from the same filtered meters as the current feed (build_feed.load_live).
Finished moves and reporter records come from the committed ledger. Page wording lives in the
page, not here. An empty store writes nothing, so the last good file stays.

Shape (short keys keep the file small):
  updated    ISO time of the last healthy ingest, or null
  players    {id, n, from, to: [[club|null, chance]], review, reports: [[date, source, headline, stage, url, outlet]]}
  done       {n, f, t, d}        d is "" unless we know the real signing date
  reporters  {n, hit, miss, ann, calls: [[date, player, from, to, stage, 1|0]]}
  news       {o, t, u, d, s, k}  k marks a story that became a rumour
"""
import csv
import html
import json
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "site"))

import build_feed
from ground_truth import trusted
from ingest import cluster, meter, store
from ingest.exclude import is_known_non_player, is_non_player
from outcome.detect import WINDOW_BOUNDS, display_club, normalize_move_date, same_club, window_for
from stagemap import STAGE_P

OUT = ROOT / "web" / "data.js"
DEALS = ROOT / "ground-truth" / "deals.csv"
CLAIMS = ROOT / "ground-truth" / "journalist_claims.csv"
NEWS_MAX = 50
SUMMARY_MAX = 220


def slug(name):
    return cluster.normalize_name(name).replace(" ", "-")


def web_url(url):
    """Only a real web link reaches a page: a feed must not be able to hand us javascript:."""
    return url if re.match(r"https?://", url or "", re.I) else ""


class Clubs:
    """One spelling per club, so "Newcastle" and "Newcastle United" share a page. The longest
    spelling seen wins; add every name before asking for one."""

    def __init__(self):
        self.names = []

    def add(self, name):
        name = display_club(name)
        if not name:
            return
        for i, known in enumerate(self.names):
            if same_club(known, name):
                if len(name) > len(known):
                    self.names[i] = name
                return
        self.names.append(name)

    def __call__(self, name):
        name = display_club(name)
        return next((k for k in self.names if same_club(k, name)), name)


def destinations(claims, clubs, reliability, pop_weight, today):
    """[[club, chance]], likeliest first. Each club is measured on its own reports, so a
    denial about one club does not drag down another. Three kinds of report cross over:
      - one naming no club counts for every club;
      - a denial naming the club he is at ("Boro insist he is not for sale") does too, but
        good news about staying (a new contract) is never evidence of a move, so it is dropped;
      - once another club has agreed a deal, earlier reports no stronger than that are dead."""
    home = cluster.provisional(claims, "from_club")
    general, by_club = [], defaultdict(list)
    for c in claims:
        to = c.get("to_club")
        if to and not same_club(to, home):
            by_club[clubs(to)].append(c)
        elif not to or c.get("stage") == "denied":
            general.append(c)
    day, p = (lambda c: c.get("claim_date") or ""), (lambda c: c.get("implied_p") or 0.0)
    agreed = [(club, c) for club, own in by_club.items() for c in own if c.get("stage") in meter.AGREED_STAGES]
    for club, own in list(by_club.items()):
        own[:] = [c for c in own if not any(other != club and day(c) and day(a) > day(c) and p(a) >= p(c)
                                            for other, a in agreed)]
        if not own:
            del by_club[club]
    if not by_club:
        by_club[None] = []
    out = []
    for club, own in by_club.items():
        m = meter.deal_probability(own + general, reliability, pop_weight, today)
        if m:
            out.append((m["percent"], max(map(day, own + general)), club))
    return [[club, pct] for pct, _, club in sorted(out, key=lambda x: (x[0], x[1]), reverse=True)]


def players(rows, conn, clubs, reliability, pop_weight, today):
    posts = {r["url"]: r for r in conn.execute("SELECT url, source, title FROM posts")}
    # Deals are kept per window, so for about three weeks after a changeover one player can have
    # two. A page has one entry per player: put the reports back together.
    merged = {}
    for m in rows:
        same = merged.setdefault(slug(m["player"]), {"player": m["player"], "claims": [], "review": False})
        same["claims"] = same["claims"] + m["claims"]
        same["review"] = same["review"] or bool(m.get("review"))
    out = []
    for pid, m in merged.items():
        to = destinations(m["claims"], clubs, reliability, pop_weight, today)
        if not to:
            continue
        reports = []
        for c in sorted(m["claims"], key=lambda c: c.get("claim_date") or "", reverse=True):
            post = posts.get(c["post_url"])
            reports.append([c.get("claim_date") or "", c.get("source_name") or "",
                            post["title"] if post else "", c.get("stage") or "",
                            web_url(c["post_url"]), post["source"] if post else ""])
        out.append({"id": pid, "n": m["player"],
                    "from": clubs(cluster.provisional(m["claims"], "from_club")),
                    "to": to, "review": m["review"], "reports": reports})
    out.sort(key=lambda p: p["reports"][0][0], reverse=True)
    return out


_FULL_DATE = re.compile(r"(?<!until )\b(\d{1,2})(?:st|nd|rd|th)? (January|February|March|April|May|June|July|August|"
                        r"September|October|November|December) (20\d\d)\b")


def evidence_days(row):
    """Every full date in a machine row's quote that could be the move, oldest first. None from a
    quote about a contract ending or a future move, and none after the day we checked."""
    notes = row.get("notes") or ""
    if re.search(r"\bwill\b|\bexpir", notes):
        return []
    days = []
    for parts in _FULL_DATE.findall(notes):
        try:
            days.append(datetime.strptime(" ".join(parts), "%d %B %Y").date().isoformat())
        except ValueError:
            continue
    return sorted(d for d in days if d <= (row.get("outcome_date") or ""))


def signed_on(row):
    """The day a move really happened, or "". A machine row's outcome_date is only the day we
    checked, so read its evidence instead, and only when that is unambiguous: a full move date,
    or a quote naming exactly one possible day. A hand-written row's date is the real one."""
    notes = row.get("notes") or ""
    if "[auto]" not in notes:
        return row.get("outcome_date") or ""
    moved = re.search(r"\(move_date ([^)]+)\)", notes)
    if moved:
        day = normalize_move_date(moved[1]) or ""
        return day if len(day) == 10 else ""
    days = evidence_days(row)
    return days[0] if len(days) == 1 else ""


def finished(deals, clubs, today):
    """Completed moves in the last two windows, newest first. Older window: only rows a person
    has checked. Newest window: machine-found ones too, exactly as the current page shows them."""
    known = sorted((w for w, (opens, _) in WINDOW_BOUNDS.items()
                    if opens <= today or w == window_for(today)), key=lambda w: WINDOW_BOUNDS[w][0])
    shown, newest = known[-2:], known[-1:]
    out = {}
    for r in deals:
        if r["window"] not in shown or is_known_non_player(r["player"]):
            continue
        if trusted(r, include_auto=r["window"] in newest) != "completed":
            continue
        out[cluster.deal_key(r["player"], r["window"])] = {
            "n": r["player"], "f": clubs(r["from_club"]), "t": clubs(r["to_club"]), "d": signed_on(r)}
    return sorted(out.values(), key=lambda d: d["d"], reverse=True)


def reporters(deals, claims, clubs):
    """Each source's record on moves reported BEFORE they were announced, one entry per move.
    Same trust gate as the scorer: only outcomes and reports a person has checked."""
    settled = {r["deal_id"]: r for r in deals if trusted(r)}
    official = {}
    for c in claims:
        if c["stage"] == "official" and c["claim_date"]:
            official[c["deal_id"]] = min(c["claim_date"], official.get(c["deal_id"], "9999"))
    best, repeats = defaultdict(dict), defaultdict(int)
    for c in claims:
        deal, stage, day = settled.get(c["deal_id"]), c["stage"], c["claim_date"]
        if not deal or (c.get("verified") or "").strip().lower() == "auto" or stage == "denied":
            continue
        happened = trusted(deal) == "completed"
        known = [d for d in (signed_on(deal), official.get(c["deal_id"]), *evidence_days(deal)[:1]) if d]
        if happened and not known:
            continue        # we cannot tell whether this call came first, so it proves nothing
        if stage == "official" or not day or (happened and day >= min(known)):
            repeats[c["source_name"]] += 1
            continue
        mine = best[c["source_name"]]
        prev = mine.get(c["deal_id"])
        if prev is None or STAGE_P.get(stage, 0) > STAGE_P.get(prev["stage"], 0):
            mine[c["deal_id"]] = c
    out = []
    for name, by_deal in best.items():
        calls = []
        for did, c in by_deal.items():
            d = settled[did]
            calls.append([c["claim_date"], d["player"], clubs(d["from_club"]), clubs(d["to_club"]),
                          c["stage"], int(trusted(d) == "completed")])
        calls.sort(key=lambda c: c[0], reverse=True)
        hit = sum(c[5] for c in calls)
        out.append({"n": name, "hit": hit, "miss": len(calls) - hit, "ann": repeats[name], "calls": calls})
    return sorted(out, key=lambda r: (-len(r["calls"]), r["n"]))


def news(conn):
    became = {r["url"] for r in conn.execute("SELECT DISTINCT post_url AS url FROM claims")}
    out = []
    for r in conn.execute("SELECT url, source, title, summary, published FROM posts"):
        text = " ".join(filter(None, [r["title"], r["summary"]]))
        if not web_url(r["url"]) or not r["title"] or is_non_player(text)[0]:
            continue
        try:
            when = parsedate_to_datetime(r["published"]).astimezone(timezone.utc)
        except (TypeError, ValueError):
            continue
        plain = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", r["summary"] or ""))).strip()
        if len(plain) > SUMMARY_MAX:
            plain = plain[:SUMMARY_MAX].rsplit(" ", 1)[0] + "…"
        out.append({"o": r["source"], "t": r["title"], "u": r["url"],
                    "d": when.strftime("%Y-%m-%dT%H:%MZ"), "s": plain, "k": r["url"] in became})
    out.sort(key=lambda n: n["d"], reverse=True)
    return out[:NEWS_MAX]


def _rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build(conn, today, deals, claims):
    """The DATA dict, or None when the store has nothing to show."""
    rows, _ = build_feed.load_live(conn, today)
    if rows is None:
        if not store.counts(conn)["claims"]:
            return None
        rows = []       # a quiet market, not an empty store: stop showing the old rumours
    reliability, pop_weight = meter.load_reliability()
    clubs = Clubs()
    for r in deals:
        clubs.add(r["from_club"])
        clubs.add(r["to_club"])
    for m in rows:
        for c in m["claims"]:
            clubs.add(c.get("from_club"))
            clubs.add(c.get("to_club"))
    return {"updated": store.get_meta(conn, store.LAST_INGEST_KEY),
            "players": players(rows, conn, clubs, reliability, pop_weight, today),
            "done": finished(deals, clubs, today),
            "reporters": reporters(deals, claims, clubs),
            "news": news(conn)}


def script(data):
    """DATA as a script. "<" is escaped so no headline can close a <script> tag."""
    return "const DATA=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + ";\n"


def main():
    data = build(store.connect(), date.today(), _rows(DEALS), _rows(CLAIMS))
    if data is None:
        print("Nothing live in the ingest store; web/data.js left as it was.")
        return
    OUT.write_text(script(data), encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)}  (" + ", ".join(
        f"{len(data[k])} {k}" for k in ("players", "done", "reporters", "news")) + ")")


if __name__ == "__main__":
    main()
