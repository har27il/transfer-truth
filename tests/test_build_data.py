"""site/build_data.py: the data file behind the new design. Driven through build() on a small
store and ledger, so the live feed's own filters are part of what is tested."""
import json
import sys
from datetime import date, timedelta
from email.utils import format_datetime
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "site"))

import build_data
import build_feed
from ingest import cluster, store
from outcome.detect import window_for
from stagemap import STAGE_P

TODAY = date(2026, 12, 28)
WIN = "2027-winter"


def _deal(did, player, frm, to, outcome="completed", window="2026-summer", day="2026-07-20",
          verified="YES", notes=""):
    return {"deal_id": did, "player": player, "from_club": frm, "to_club": to, "window": window,
            "outcome": outcome, "outcome_date": day, "verified": verified, "notes": notes}


def _report(did, source, day, stage, verified="YES", quote="B Town want him"):
    return {"raw_quote": quote, "deal_id": did, "source_name": source, "claim_date": day, "stage": stage, "verified": verified}


class World:
    def __init__(self, tmp_path, monkeypatch):
        self.conn, self.path = store.connect(":memory:"), tmp_path / "deals.csv"
        self.deals, self.claims, self.before, self.n = [], [], (), 0
        monkeypatch.setattr(build_feed, "DEALS", self.path)

    def post(self, title, days_ago=1, url=None, summary="", source="BBC Sport", published=None):
        self.n += 1
        url = url or f"https://example.com/{self.n}"
        when = datetime(2026, 12, 28, 9, tzinfo=timezone.utc) - timedelta(days=days_ago)
        store.add_post(self.conn, {"url": url, "source": source, "title": title, "summary": summary,
                                   "published": published or format_datetime(when)})
        return url

    def claim(self, player, frm, to, stage, days_ago=1, title="A headline", source="BBC Sport", url=None):
        url = self.post(title, days_ago, url, source=source)
        store.add_claim(self.conn, {
            "post_url": url, "deal_key": cluster.deal_key(player, WIN), "player": player,
            "from_club": frm, "to_club": to, "stage": stage, "implied_p": STAGE_P[stage],
            "source_name": source, "source_identifiable": 1, "direction_confidence": 0.9,
            "fee_eur": None, "claim_date": (TODAY - timedelta(days=days_ago)).isoformat()})

    def build(self):
        import csv
        with open(self.path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(_deal("", "", "", "")))
            w.writeheader()
            w.writerows(self.deals)
        return build_data.build(self.conn, TODAY, self.deals, self.claims, self.before)


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


def test_empty_store_leaves_the_last_good_file_alone(tmp_path, monkeypatch):
    out = tmp_path / "data.js"
    out.write_text("last good", encoding="utf-8")
    empty = store.connect(":memory:")
    monkeypatch.setattr(build_data, "OUT", out)
    monkeypatch.setattr(build_data.store, "connect", lambda *a, **k: empty)
    build_data.main()
    assert out.read_text(encoding="utf-8") == "last good"


def test_each_club_is_measured_on_its_own_reports(world):
    world.claim("Ann Example", "Leipzig", "Arsenal", "denied")
    world.claim("Ann Example", "Leipzig", "Chelsea", "talks")
    [p] = world.build()["players"]
    assert p["to"] == [["Chelsea", 35], ["Arsenal", 2]]
    assert len(p["reports"]) == 2


def test_one_club_gets_the_same_number_as_the_live_feed(world):
    world.claim("Sam Example", "Leipzig", "Arsenal", "interest", 9)
    world.claim("Sam Example", "Leipzig", "Arsenal", "talks", 2, source="Sky Sports")
    world.claim("Sam Example", "Leipzig", "Arsenal", "denied", 1, source="The Guardian")
    [p] = world.build()["players"]
    [m] = build_feed.load_live(world.conn, TODAY)[0]
    assert p["to"] == [["Arsenal", m["percent"]]]


def test_a_move_to_the_club_he_is_already_at_names_no_club(world):
    world.claim("Will Example", "Middlesbrough", "Middlesbrough", "denied")
    [p] = world.build()["players"]
    assert p["from"] == "Middlesbrough" and p["to"] == [[None, 2]]


def test_news_that_he_is_staying_never_raises_the_chance_of_leaving(world):
    world.claim("Stay Example", "Leeds", "Arsenal", "interest", 5)
    world.claim("Stay Example", "Leeds", "Leeds United", "agreement", 1)      # a new contract
    [p] = world.build()["players"]
    assert p["to"] == [["Arsenal", 15]] and len(p["reports"]) == 2


def test_a_deal_agreed_elsewhere_ends_the_earlier_rumour_but_mere_talks_do_not(world):
    world.claim("Hijack Example", "Leeds", "Arsenal", "agreement", 18)
    world.claim("Hijack Example", "Leeds", "Chelsea", "here_we_go", 1)
    world.claim("Open Example", "Leeds", "Arsenal", "interest", 18)
    world.claim("Open Example", "Leeds", "Chelsea", "talks", 1)
    world.claim("Dispute Example", "Leeds", "Arsenal", "here_we_go", 3)
    world.claim("Dispute Example", "Leeds", "Chelsea", "agreement", 1)        # weaker: both stand
    to = {p["n"]: p["to"] for p in world.build()["players"]}
    assert to["Hijack Example"] == [["Chelsea", 99]]
    assert to["Open Example"] == [["Chelsea", 35], ["Arsenal", 15]]
    assert to["Dispute Example"] == [["Arsenal", 99], ["Chelsea", 80]]


def test_a_report_naming_no_club_only_counts_when_it_can_mean_one_club(world):
    world.claim("Ruled Out", "Leeds", "Arsenal", "denied", 8)
    world.claim("Ruled Out", "Leeds", "Chelsea", "interest", 8)
    world.claim("Ruled Out", "Leeds", None, "agreement", 3)          # must be Chelsea
    world.claim("Two Open", "Leeds", "Arsenal", "interest", 8)
    world.claim("Two Open", "Leeds", "Chelsea", "talks", 8)
    world.claim("Two Open", "Leeds", None, "agreement", 3)           # could be either
    world.claim("None Open", "Leeds", "Arsenal", "denied", 8)
    world.claim("None Open", "Leeds", None, "agreement", 3)          # somebody else
    to = {p["n"]: p["to"] for p in world.build()["players"]}
    assert to["Ruled Out"] == [["Chelsea", 80], ["Arsenal", 2]]
    assert to["Two Open"] == [["Chelsea", 35], ["Arsenal", 15]]
    assert to["None Open"] == [[None, 80], ["Arsenal", 2]]


def test_an_agreement_that_fell_through_does_not_end_the_other_rumours(world):
    world.claim("Back On", "Leeds", "Arsenal", "talks", 8)
    world.claim("Back On", "Leeds", "Chelsea", "agreement", 6)
    world.claim("Back On", "Leeds", "Chelsea", "denied", 1)
    [p] = world.build()["players"]
    assert ["Arsenal", 35] in p["to"] and len(p["to"]) == 2


def test_a_denial_naming_no_club_also_stops_an_agreement_ending_the_other_rumours(world):
    world.claim("Off Again", "Leeds", "Arsenal", "talks", 8)
    world.claim("Off Again", "Leeds", "Chelsea", "agreement", 7)
    world.claim("Off Again", "Leeds", None, "denied", 6)
    [p] = world.build()["players"]
    assert {club for club, _ in p["to"]} == {"Arsenal", "Chelsea"}


def test_each_report_says_which_club_it_is_about(world):
    world.claim("Ann Example", "Leipzig", "Spurs", "talks", 1)
    world.claim("Ann Example", "Leipzig", None, "interest", 2)
    world.claim("Bob Example", "Leipzig", "Tottenham Hotspur", "talks", 3)
    [ann] = [p for p in world.build()["players"] if p["id"] == "ann-example"]
    assert [r[6] for r in ann["reports"]] == ["Tottenham Hotspur", None]


def test_a_new_contract_under_another_spelling_of_his_club_is_not_a_move(world):
    world.claim("Stay Example", "Monaco", "Arsenal", "talks", 5)
    world.claim("Stay Example", "Monaco", "AS Monaco", "agreement", 1)
    [p] = world.build()["players"]
    assert p["from"] == "AS Monaco" and p["to"] == [["Arsenal", 35]]


def test_a_new_contract_is_not_a_move_when_the_report_adds_the_league(world):
    world.claim("Stay Example", "Monaco", "Arsenal", "talks", 5)
    world.claim("Stay Example", "Monaco", "Ligue 1 club AS Monaco", "agreement", 1)
    [p] = world.build()["players"]
    assert len(p["reports"]) == 2 and p["to"] == [["Arsenal", 35]]


def test_a_club_disputed_on_one_day_is_still_open_for_reports_naming_no_club(world):
    """Same rule as `shut`: two clubs are possible, so a report naming none cannot be pinned on one."""
    world.claim("Disputed", "Leeds", "Chelsea", "talks", 1)
    world.claim("Disputed", "Leeds", "Chelsea", "denied", 1)
    world.claim("Disputed", "Leeds", "Arsenal", "interest", 2)
    world.claim("Disputed", "Leeds", None, "agreement", 1)
    [p] = world.build()["players"]
    assert p["shut"] == [] and p["loose"] is False and dict(p["to"])["Arsenal"] == 15


def test_the_page_is_told_where_reports_naming_no_club_were_counted(world):
    world.claim("One Open", "Leeds", "Chelsea", "interest", 18)
    world.claim("One Open", "Leeds", "Chelsea", "denied", 6)          # shut, yet its number is above 2%
    world.claim("One Open", "Leeds", "Arsenal", "interest", 8)
    world.claim("One Open", "Leeds", None, "agreement", 1)
    world.claim("Two Open", "Leeds", "Chelsea", "interest", 5)
    world.claim("Two Open", "Leeds", "Arsenal", "interest", 5)
    world.claim("Two Open", "Leeds", None, "agreement", 1)
    world.claim("None Named", "Leeds", None, "talks", 1)
    ps = {p["n"]: p for p in world.build()["players"]}
    assert dict(ps["One Open"]["to"])["Chelsea"] > 2
    assert [ps[n]["loose"] for n in ("One Open", "Two Open", "None Named")] == ["Arsenal", False, None]


def test_a_club_is_shut_when_its_newest_report_rules_it_out(world):
    world.claim("Off Now", "Leeds", "Arsenal", "agreement", 3)
    world.claim("Off Now", "Leeds", "Arsenal", "denied", 0)
    world.claim("Back On", "Leeds", "Arsenal", "denied", 3)
    world.claim("Back On", "Leeds", "Arsenal", "interest", 1)
    world.claim("Disputed", "Leeds", "Arsenal", "here_we_go", 1)
    world.claim("Disputed", "Leeds", "Arsenal", "denied", 1)          # same day: contested, not off
    world.claim("Not For Sale", "Leeds", "Arsenal", "interest", 3)
    world.claim("Not For Sale", "Leeds", None, "denied", 1)
    ps = {p["n"]: p for p in world.build()["players"]}
    assert ps["Off Now"]["to"][0][1] > 30                             # the number alone would mislead
    assert {n: p["shut"] for n, p in ps.items()} == {
        "Off Now": ["Arsenal"], "Back On": [], "Disputed": [], "Not For Sale": ["Arsenal"]}


def test_a_club_still_possible_comes_before_one_ruled_out(world):
    world.claim("Two Clubs", "Leeds", "Arsenal", "agreement", 2)
    world.claim("Two Clubs", "Leeds", "Arsenal", "denied", 1)
    world.claim("Two Clubs", "Leeds", "Chelsea", "interest", 0)
    [p] = world.build()["players"]
    chances = dict(p["to"])
    assert p["shut"] == ["Arsenal"] and chances["Arsenal"] > chances["Chelsea"]      # the number alone would put Arsenal first
    assert [c for c, _ in p["to"]] == ["Chelsea", "Arsenal"]


def test_other_spellings_lead_to_the_one_shown_and_never_to_a_different_club(world):
    world.claim("Ann Example", "Monaco", "Dundee", "talks")
    world.deals = [_deal("1", "One", "AS Monaco", "Dundee United")]
    names = world.build()["aka"]
    assert names["Monaco"] == "AS Monaco" and "Dundee United" not in names and "Dundee" not in names


def test_a_spelling_nobody_uses_any_more_still_leads_to_the_club(world, tmp_path, monkeypatch):
    out = tmp_path / "data.js"
    assert build_data.known_names(out) == set()
    world.claim("Ann Example", "Leeds", "AS Monaco", "talks")
    out.write_text(build_data.script(world.build()), encoding="utf-8")
    assert build_data.known_names(out) == {"Leeds", "AS Monaco"}
    later = World(tmp_path, monkeypatch)
    later.claim("Bob Example", "Leeds", "Monaco", "talks")
    later.before = build_data.known_names(out)
    data = later.build()
    assert data["players"][0]["to"][0][0] == "Monaco" and data["aka"] == {"AS Monaco": "Monaco"}
    out.write_text(build_data.script(data), encoding="utf-8")
    assert "AS Monaco" in build_data.known_names(out)                 # and the day after that


def test_a_finished_move_says_until_when_reports_were_about_it(world):
    world.claim("Live Example", "Leipzig", "Arsenal", "talks")
    world.deals = [_deal("1", "Checked Old", "A Town", "B Town")]
    [d] = world.build()["done"]
    assert d["w"] == "2026-10-01"
    assert window_for(date(2026, 10, 1)) == "2026-summer" and window_for(date(2026, 10, 2)) == WIN


@pytest.mark.parametrize("dies", ["write_text", "replace"])
def test_a_run_that_dies_while_writing_leaves_the_last_good_file(tmp_path, monkeypatch, dies):
    out, real = tmp_path / "data.js", Path.write_text
    out.write_text("last good", encoding="utf-8")
    calls = []

    def half(path, text, **kw):
        calls.append(path)
        real(path, text[:3], **kw)
        raise OSError("disk full")

    def stop(*a):
        calls.append(a)
        raise OSError("locked")
    if dies == "write_text":
        monkeypatch.setattr(Path, "write_text", half)
    else:
        monkeypatch.setattr(build_data.os, "replace", stop)
    with pytest.raises(OSError):
        build_data.write(out, "const DATA={};")
    assert calls and out.read_text(encoding="utf-8") == "last good" and [p.name for p in tmp_path.iterdir()] == ["data.js"]


def test_the_page_is_told_when_each_window_opens_and_shuts(world):
    world.claim("Live Example", "Leipzig", "Arsenal", "talks")
    assert ["Winter", "2027-01-01T00:00:00Z", "2027-02-01T23:00:00Z"] in world.build()["windows"]


def test_one_entry_per_player_across_a_window_changeover(world):
    world.claim("Ann Example", "Leipzig", "Arsenal", "interest", 5)
    world.claim("Ann Example", "Leipzig", "Arsenal", "talks", 1)
    world.conn.execute("UPDATE claims SET deal_key = 'ann example|2027-summer' WHERE stage = 'talks'")
    assert len(build_feed.load_live(world.conn, TODAY)[0]) == 2                # really is split
    [p] = world.build()["players"]
    assert p["id"] == "ann-example" and len(p["reports"]) == 2 and p["to"] == [["Arsenal", 35]]


def test_a_quiet_market_clears_the_old_rumours_and_keeps_the_rest(world):
    world.claim("Old Example", "Leipzig", "Arsenal", "talks", days_ago=30)
    world.deals = [_deal("1", "Checked Old", "A Town", "B Town")]
    data = world.build()
    assert data["players"] == [] and len(data["done"]) == 1 and len(data["news"]) == 1


def test_settled_deals_and_non_players_never_show_as_live(world):
    world.claim("Gone Example", "Leipzig", "Arsenal", "talks")
    world.claim("Xabi Alonso", "Leverkusen", "Chelsea", "interest")
    world.claim("Lauren Davidson", "SK Brann", "Tottenham", "agreement")
    world.claim("Still Example", "Leipzig", "Arsenal", "talks")
    world.deals = [_deal("1", "Gone Example", "Leipzig", "Arsenal", window=WIN, day="2026-12-27")]
    assert [p["n"] for p in world.build()["players"]] == ["Still Example"]


def test_one_spelling_per_club(world):
    world.claim("Ann Example", "Newcastle", "Spurs", "talks")
    world.claim("Bob Example", "Newcastle United", "Tottenham Hotspur", "talks")
    ps = world.build()["players"]
    assert {(p["from"], p["to"][0][0]) for p in ps} == {("Newcastle United", "Tottenham Hotspur")}


def test_one_spelling_for_clubs_written_with_and_or_as(world):
    world.claim("Ann Example", "Brighton and Hove Albion", "Monaco", "talks")
    world.claim("Bob Example", "Brighton & Hove Albion", "AS Monaco", "talks")
    ps = world.build()["players"]
    assert len({(p["from"], p["to"][0][0]) for p in ps}) == 1 and ps[0]["to"][0][0] == "AS Monaco"


AUTO = "[auto] player joined Leeds - the rumoured destination"


@pytest.mark.parametrize("notes, expected", [
    ("Signed on deadline day", "2026-07-20"),                                        # hand-written
    (AUTO + ' (move_date 2026-07-11) | "He signed in July 2026"', "2026-07-11"),
    (AUTO + ' (move_date 2026-07) | "Signed in July 2026"', ""),                     # month only
    (AUTO + " | On 17 July 2026, he signed until 30 June 2030.", "2026-07-17"),
    (AUTO + " | In July 2026, he signed a five-year deal.", ""),
    (AUTO + " | He will leave on 30 June 2026, upon the expiry of his contract.", ""),
    (AUTO + " | Released on 1 July 2026, he signed on 9 July 2026.", ""),            # which one?
    (AUTO + " | On 2 July 2026, the clubs agreed a deal and he signed.", ""),        # agreed, not signed
    (AUTO + " | On 2 July 2026, it was said he would be leaving. He joined later.", ""),
    (AUTO + " | Leeds presented him on 2 July 2026.", ""),
    (AUTO + ' (move_date 2027-01-01) | "He joined on a free"', ""),                  # still ahead
    (AUTO + " | He signed on 9 July 2025.", ""),                                     # last season
    (AUTO + ' (move_date 2025-07-09) | "He signed"', ""),
    (AUTO + " | On 2nd July 2026, he signed.", "2026-07-02"),
    (AUTO + " | Under contract until 30 June 2026, he then signed.", ""),
    (AUTO + " | Until 30 June 2026 he was a Leeds player. He signed later.", ""),
    (AUTO + " | On 25 July 2026, he signed.", ""),                                   # after we checked
])
def test_a_signing_date_is_shown_only_when_known(notes, expected):
    assert build_data.signed_on(_deal("1", "A", "B", "C", notes=notes)) == expected


def test_done_needs_a_checked_row_except_in_the_newest_window(world):
    world.claim("Live Example", "Leipzig", "Arsenal", "talks")
    world.deals = [_deal("1", "Checked Old", "A Town", "B Town"),
                   _deal("2", "Unchecked Old", "A Town", "B Town", verified="auto"),
                   _deal("3", "Unchecked New", "A Town", "B Town", window=WIN, verified="auto"),
                   _deal("4", "Collapsed Old", "A Town", "B Town", outcome="collapsed"),
                   _deal("6", "Her Example", "A Town", "B Town", window=WIN, verified="auto",
                         notes="[auto] | She joined Women's Super League club B Town."),
                   _deal("5", "Too Old", "A Town", "B Town", window="2025-summer")]
    assert {d["n"] for d in world.build()["done"]} == {"Checked Old", "Unchecked New"}


def test_reporters_only_get_credit_for_calls_made_before_the_announcement(world):
    world.claim("Live Example", "Leipzig", "Arsenal", "talks")
    world.deals = [_deal("1", "Happened One", "A Town", "B Town"),
                   _deal("2", "Fell Through", "A Town", "B Town", outcome="collapsed"),
                   _deal("3", "Not Checked", "A Town", "B Town", verified="auto")]
    world.claims = [_report("1", "Early", "2026-07-01", "interest"),
                    _report("1", "Early", "2026-07-10", "agreement"),     # same move: counted once
                    _report("2", "Early", "2026-07-05", "talks"),
                    _report("2", "Early", "2026-07-06", "denied"),        # not a prediction of the move
                    _report("2", "Sceptic", "2026-07-06", "denied"),      # said no, was right: not a miss
                    _report("3", "Early", "2026-07-05", "talks"),         # outcome not checked
                    _report("1", "Late", "2026-07-20", "here_we_go"),     # same day: a repeat
                    _report("1", "Unreviewed", "2026-07-01", "talks", verified="auto")]
    [r] = world.build()["reporters"]
    assert (r["n"], r["hit"], r["miss"]) == ("Early", 1, 1)
    assert [c[4] for c in r["calls"] if c[5]] == ["agreement"]


def test_an_unknown_announcement_day_earns_no_credit(world):
    """outcome_date on a machine row is the day WE checked, which can be weeks late."""
    world.claim("Live Example", "Leipzig", "Arsenal", "talks")
    world.deals = [_deal("1", "No Date", "A Town", "B Town", notes=AUTO + " | In July 2026, he signed."),
                   _deal("2", "Club Said So", "A Town", "B Town", notes=AUTO + " | In July 2026, he signed."),
                   _deal("3", "Two Dates", "A Town", "B Town",
                         notes=AUTO + " | Agreed on 2nd June 2026, he signed on 9 July 2026.")]
    world.deals.append(_deal("4", "Pre-agreed", "A Town", "B Town", day="2026-12-28", window=WIN,
                             notes=AUTO + ' (move_date 2027-01-01) | "He will join on 1 January 2027."'))
    world.deals.append(_deal("5", "Late Word", "A Town", "B Town", notes=AUTO + " | In July 2026, he signed."))
    world.claims = [_report("1", "Paper", "2026-07-10", "talks"),
                    _report("5", "Paper", "2026-07-22", "here_we_go"),        # we knew by the 20th
                    _report("5", "Club", "2026-07-25", "official", verified="auto"),
                    _report("4", "Paper", "2026-12-30", "here_we_go"),        # already public by then
                    _report("2", "Paper", "2026-07-04", "talks"),
                    _report("2", "Paper", "2026-07-08", "talks"),
                    _report("2", "Club", "2026-07-06", "official", verified="auto"),
                    _report("3", "Paper", "2026-06-20", "advanced")]
    [r] = world.build()["reporters"]
    assert [(c[1], c[0]) for c in r["calls"]] == [("Club Said So", "2026-07-04")] and r["ann"] == 3


def test_a_reporter_is_only_judged_on_the_club_they_named(world):
    """The ledger files every report under the club he finally joined. Newcastle's agreed deal
    for a player who then joined Aston Villa is not a correct call."""
    world.claim("Live Example", "Leipzig", "Arsenal", "talks")
    world.deals = [_deal("1", "One", "A Town", "Aston Villa"), _deal("2", "Two", "A Town", "Manchester United"),
                   _deal("3", "Three", "A Town", "Tottenham Hotspur", outcome="collapsed"),
                   _deal("4", "Four", "A Town", "Manchester City", outcome="unknown")]
    q = lambda did, src, quote: _report(did, src, "2026-07-01", "talks", quote=quote)
    world.claims = [q("1", "Wrong", "Newcastle agree deal for One"), q("1", "Right", "Villa want One"),
                    q("2", "Wrong", "Manchester City close in on Two"), q("2", "Right", "Man Utd target Two"),
                    q("3", "Wrong", "Three set to leave"), q("3", "Right", "Spurs bid for Three")]
    [r] = world.build()["reporters"]
    assert (r["n"], r["hit"], r["miss"]) == ("Right", 2, 1)


def test_a_nickname_inside_another_clubs_name_does_not_count(world):
    world.claim("Live Example", "Leipzig", "Arsenal", "talks")
    world.deals = [_deal("1", "One", "A Town", "Real Madrid"), _deal("2", "Two", "A Town", "Atletico Madrid"),
                   _deal("3", "Three", "A Town", "Brighton & Hove Albion"),
                   _deal("4", "Four", "Brighton and Hove Albion", "B Town", outcome="unknown")]
    q = lambda did, src, quote: _report(did, src, "2026-07-01", "talks", quote=quote)
    world.claims = [q("1", "Wrong", "Atletico Madrid agree a deal for One"),
                    q("1", "Right", "Madrid agree a deal for One"), q("3", "Right", "Brighton bid for Three")]
    [r] = world.build()["reporters"]
    assert (r["n"], r["hit"]) == ("Right", 2)


def test_british_summer_time_is_not_read_as_utc(world):
    world.claim("Live Example", "Leipzig", "Arsenal", "talks")
    world.post("Summer story", published="Mon, 03 Aug 2026 09:00:00 BST")
    assert {n["t"]: n["d"] for n in world.build()["news"]}["Summer story"] == "2026-08-03T08:00Z"


def test_news_is_newest_first_plain_text_and_safe_links_only(world):
    world.claim("Live Example", "Leipzig", "Arsenal", "talks", days_ago=3, title="Older rumour")
    world.post("Newer story", 1, summary="<p>Plain   &amp; short</p>")
    world.post("Bad link", 1, url="javascript:alert(1)")
    world.post("Women's Super League round-up", 1)
    n = world.build()["news"]
    assert [(x["t"], x["k"]) for x in n] == [("Newer story", False), ("Older rumour", True)]
    assert n[0]["s"] == "Plain & short"


def test_a_headline_cannot_break_out_of_the_script(world):
    world.claim("Live Example", "Leipzig", "Arsenal", "talks", title="</script><img src=x>")
    text = build_data.script(world.build())
    assert "<" not in text
    data = json.loads(text[len("const DATA="):].rstrip(";\n"))
    assert data["players"][0]["reports"][0][2] == "</script><img src=x>"
