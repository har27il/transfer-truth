#!/usr/bin/env python3
"""Write web/data.js: everything the new pages show, as one script (`const DATA = {...}`).

    python site/build_data.py

Live rumours come from the same filtered meters as the current feed (build_feed.load_live).
Finished moves and reporter records come from the committed ledger. Page wording lives in the
page, not here. An empty store writes nothing, so the last good file stays.

Shape (short keys keep the file small):
  updated    ISO time of the last healthy ingest, or null
  windows    [[label, opens, closes]] in UTC, so the page's wording follows the market
  aka        {other spelling: the one shown}, so a saved club or an old link still works
  players    {id, n, from, to: [[club|null, chance]], loose, shut, review, reports: [[date, source, headline, stage, url, outlet, club|null]]}
             loose: the club that reports naming none were counted for, null if "no club named", false if nobody
             shut: the clubs whose newest report rules the move out, whatever the blended chance still says
  done       {n, f, t, d, w}     d is "" unless we know the real signing date; w is the last day a
             report still belongs to the window he moved in, so an old move never answers a newer call
  reporters  {n, hit, miss, ann, calls: [[date, player, from, to, stage, 1|0]]}
  news       {o, t, u, d, s, k}  k marks a story that became a rumour
"""
import csv
import html
import json
import os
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
import windows
from ground_truth import trusted
from ingest import cluster, meter, store
from ingest.exclude import is_known_non_player, is_non_player
from outcome.detect import (WINDOW_BOUNDS, _ALIASES, _DEADLINE_GRACE, display_club, normalize_move_date,
                            outside_window, same_club, window_for)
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


def one_club(a, b):
    """same_club, plus spellings that only matter for showing one name per club. The qualifier
    goes first, or the "AS" in "Ligue 1 club AS Monaco" is not at the start."""
    plain = lambda n: re.sub(r"^AS (?=\w)", "", display_club(n).replace(" and ", " & "))
    return same_club(plain(a), plain(b))


class Clubs:
    """One spelling per club, so "Newcastle" and "Newcastle United" share a page. The longest
    spelling seen wins; add every name before asking for one."""

    def __init__(self):
        self.names, self.seen = [], set()

    def add(self, name):
        name = display_club(name)
        if not name:
            return
        self.seen.add(name)
        for i, known in enumerate(self.names):
            if one_club(known, name):
                if len(name) > len(known):
                    self.names[i] = name
                return
        self.names.append(name)

    def __call__(self, name):
        name = display_club(name)
        return next((k for k in self.names if one_club(k, name)), name)


def aka(clubs, before=()):
    """`before`: names the last file knew. A reader may have saved one nobody uses today."""
    return {name: clubs(name) for name in sorted(clubs.seen | set(before)) if clubs(name) != name}


def known_names(path):
    """Every club name in the last data file, shown or led from; empty if it cannot be read."""
    try:
        last = json.loads(path.read_text(encoding="utf-8").removeprefix("const DATA=").rstrip().removesuffix(";"))
        shown = {c for p in last["players"] for c in (p["from"], *(t[0] for t in p["to"])) if c}
        return shown | set(last.get("aka", {}))
    except (OSError, ValueError, KeyError):
        return set()


def ruled_out(claims):
    """The newest day's reports all say no. A denial and a rumour on one day is contested, not off."""
    newest = max(c.get("claim_date") or "" for c in claims)
    return all(c.get("stage") == "denied" for c in claims if (c.get("claim_date") or "") == newest)


def destinations(claims, clubs, reliability, pop_weight, today):
    """([[club, chance]], loose, shut), likeliest first but any ruled out last; `loose` and `shut` are described at the top. Each club is measured on its own reports, so a
    denial about one club does not drag down another. What crosses over:
      - a denial naming no club, or the club he is at ("Boro insist he is not for sale"),
        counts against every club. Good news about staying (a new contract) is dropped;
      - good news naming no club counts only when it can mean just one club: the one still
        open, or an unnamed one if every named club has been ruled out;
      - once another club has agreed a deal that still stands, earlier reports no stronger
        than that are dead."""
    home = cluster.provisional(claims, "from_club")
    day, p = (lambda c: c.get("claim_date") or ""), (lambda c: c.get("implied_p") or 0.0)
    denied = lambda c: c.get("stage") == "denied"
    against, unnamed, by_club = [], [], defaultdict(list)
    for c in claims:
        to = c.get("to_club")
        if to and not one_club(to, home):
            by_club[clubs(to)].append(c)
        elif denied(c):
            against.append(c)
        elif not to:
            unnamed.append(c)
    agreed = [(club, c) for club, own in by_club.items() for c in own
              if c.get("stage") in meter.AGREED_STAGES
              and not any(denied(d) and day(d) >= day(c) for d in own + against)]
    for club, own in list(by_club.items()):
        own[:] = [c for c in own if not any(other != club and day(c) and day(a) > day(c) and p(a) >= p(c)
                                            for other, a in agreed)]
        if not own:
            del by_club[club]
    still_open = [club for club, own in by_club.items() if not ruled_out(own)]
    loose = False
    if len(still_open) == 1:
        loose = still_open[0]
        by_club[loose] += unnamed
    elif not still_open and (unnamed or not by_club):
        loose = None
        by_club[None] = unnamed
    out, shut = [], []
    for club, own in by_club.items():
        m = meter.deal_probability(own + against, reliability, pop_weight, today)
        if m:
            if ruled_out(own + against):
                shut.append(club)
            out.append((m["percent"], max(map(day, own + against)), club))
    return [[club, pct] for pct, _, club in sorted(out, key=lambda x: (x[2] not in shut, x[0], x[1]), reverse=True)], loose, shut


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
        to, loose, shut = destinations(m["claims"], clubs, reliability, pop_weight, today)
        if not to:
            continue
        reports = []
        for c in sorted(m["claims"], key=lambda c: c.get("claim_date") or "", reverse=True):
            post = posts.get(c["post_url"])
            reports.append([c.get("claim_date") or "", c.get("source_name") or "",
                            post["title"] if post else "", c.get("stage") or "",
                            web_url(c["post_url"]), post["source"] if post else "",
                            clubs(c.get("to_club")) or None])
        out.append({"id": pid, "n": m["player"],
                    "from": clubs(cluster.provisional(m["claims"], "from_club")),
                    "to": to, "loose": loose, "shut": shut, "review": m["review"], "reports": reports})
    out.sort(key=lambda p: p["reports"][0][0], reverse=True)
    return out


_FULL_DATE = re.compile(r"(?<!until )\b(\d{1,2})(?:st|nd|rd|th)? (January|February|March|April|May|June|July|August|"
                        r"September|October|November|December) (20\d\d)\b", re.I)


def _possible(day, row):
    """Could the move have happened that day? Not after we checked, and not in another season."""
    return bool(day) and day <= (row.get("outcome_date") or "") and not outside_window(day, row.get("window"))


def _dates_in(text):
    days = []
    for parts in _FULL_DATE.findall(text):
        try:
            days.append(datetime.strptime(" ".join(parts), "%d %B %Y").date().isoformat())
        except ValueError:
            continue
    return days


def evidence_days(row):
    """Every full date in a machine row's quote that could be the move or its announcement,
    oldest first. None from a quote about a contract ending or a future move."""
    notes = row.get("notes") or ""
    if re.search(r"\bwill\b|\bexpir", notes):
        return []
    return sorted(d for d in _dates_in(notes) if _possible(d, row))


_SIGNED = re.compile(r"\b(?:signed|joined|completed|returned|moved)\b", re.I)
_ONLY_AGREED = re.compile(r"\b(?:agreed|agreement|would|announced that)\b", re.I)


def signed_on(row):
    """The day a move really happened, or "". A machine row's outcome_date is only the day we
    checked, so read its evidence instead, and only when that is unambiguous: one possible day,
    in words that say he signed, not that a deal was agreed. A hand-written row's date is the
    real one."""
    notes = row.get("notes") or ""
    if "[auto]" not in notes:
        return row.get("outcome_date") or ""
    quote = notes.split("|", 1)[1] if "|" in notes else ""
    if _ONLY_AGREED.search(quote) or not _SIGNED.search(quote):
        return ""
    moved = re.search(r"\(move_date ([^)]+)\)", notes)
    if moved:
        day = normalize_move_date(moved[1]) or ""
        return day if len(day) == 10 and _possible(day, row) else ""
    days = evidence_days(row)
    return days[0] if len(days) == 1 else ""


def finished(deals, clubs, today):
    """Completed moves in the last two windows, newest first. Older window: only rows a person
    has checked. Newest window: machine-found ones too, so January moves show the day we find them.
    A machine row's quote can give away a women's signing that the list of names misses."""
    known = sorted((w for w, (opens, _) in WINDOW_BOUNDS.items()
                    if opens <= today or w == window_for(today)), key=lambda w: WINDOW_BOUNDS[w][0])
    shown, newest = known[-2:], known[-1:]
    out = {}
    for r in deals:
        if r["window"] not in shown or is_known_non_player(r["player"]) or is_non_player(r["notes"])[0]:
            continue
        if trusted(r, include_auto=r["window"] in newest) != "completed":
            continue
        out[cluster.deal_key(r["player"], r["window"])] = {
            "n": r["player"], "f": clubs(r["from_club"]), "t": clubs(r["to_club"]), "d": signed_on(r),
            "w": (WINDOW_BOUNDS[r["window"]][1] + _DEADLINE_GRACE).isoformat()}
    return sorted(out.values(), key=lambda d: d["d"], reverse=True)


# Words many clubs share, so they cannot identify one: "Newcastle" is enough, "United" is not.
_SHARED = {"united", "city", "town", "hotspur", "wanderers", "albion", "rovers", "athletic", "county",
           "fc", "afc", "cf", "sc", "ac", "rb", "club", "hove"}


def club_named(club, text, clubs):
    """Does a headline name this club, in full, by nickname ("Man Utd", "Spurs") or by the part
    of its name no other club here has ("Villa" for Aston Villa, but not "Manchester")?"""
    text = f" {cluster.normalize_name(text)} "
    full = cluster.normalize_name(club)
    rivals = [cluster.normalize_name(k) for k in clubs.names if not one_club(k, club)]
    others = {w for k in rivals for w in k.split()}
    words = {w for w in full.split() if len(w) > 3 and w not in _SHARED and w not in others}
    if any(f" {w} " in text for w in words | {full}):
        return True
    for k in rivals:                    # "Atletico Madrid" is not a mention of "Madrid"
        text = text.replace(f" {k} ", " | ")
    return any(f" {k} " in text for k in _ALIASES if same_club(k, club))


def reporters(deals, claims, clubs):
    """Each source's record on moves reported BEFORE they were announced, one entry per move.
    Same trust gate as the scorer: only outcomes and reports a person has checked. The ledger
    keeps the deal's club, not the report's, so a report counts only if its own words name it."""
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
        if stage == "official" or not day or (happened and day >= min(known + [deal["outcome_date"]])):
            repeats[c["source_name"]] += 1
            continue
        if not club_named(deal["to_club"], c["raw_quote"], clubs):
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
            when = parsedate_to_datetime(re.sub(r"\bBST$", "+0100", r["published"] or "")).astimezone(timezone.utc)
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


def build(conn, today, deals, claims, before=()):
    """The DATA dict, or None when the store has nothing to show. `before`: see aka()."""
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
            "windows": [[label, windows._iso(opens), windows._iso(closes)] for _, label, opens, closes in windows.WINDOWS],
            "aka": aka(clubs, before),
            "players": players(rows, conn, clubs, reliability, pop_weight, today),
            "done": finished(deals, clubs, today),
            "reporters": reporters(deals, claims, clubs),
            "news": news(conn)}


def script(data):
    """DATA as a script. "<" is escaped so no headline can close a <script> tag."""
    return "const DATA=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + ";\n"


def write(path, text):
    """All or nothing: a run that dies halfway must not leave half a file for the site to serve."""
    part = path.with_name(path.name + ".part")
    try:
        part.write_text(text, encoding="utf-8")
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)


def main():
    data = build(store.connect(), date.today(), _rows(DEALS), _rows(CLAIMS), known_names(OUT))
    if data is None:
        print("Nothing live in the ingest store; web/data.js left as it was.")
        return
    write(OUT, script(data))
    print(f"Wrote {OUT.relative_to(ROOT)}  (" + ", ".join(
        f"{len(data[k])} {k}" for k in ("players", "done", "reporters", "news")) + ")")


if __name__ == "__main__":
    main()
