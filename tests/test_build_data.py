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
from stagemap import STAGE_P

TODAY = date(2026, 12, 28)
WIN = "2027-winter"


def _deal(did, player, frm, to, outcome="completed", window="2026-summer", day="2026-07-20",
          verified="YES", notes=""):
    return {"deal_id": did, "player": player, "from_club": frm, "to_club": to, "window": window,
            "outcome": outcome, "outcome_date": day, "verified": verified, "notes": notes}


def _report(did, source, day, stage, verified="YES"):
    return {"deal_id": did, "source_name": source, "claim_date": day, "stage": stage, "verified": verified}


class World:
    def __init__(self, tmp_path, monkeypatch):
        self.conn, self.path = store.connect(":memory:"), tmp_path / "deals.csv"
        self.deals, self.claims, self.n = [], [], 0
        monkeypatch.setattr(build_feed, "DEALS", self.path)

    def post(self, title, days_ago=1, url=None, summary="", source="BBC Sport"):
        self.n += 1
        url = url or f"https://example.com/{self.n}"
        when = datetime(2026, 12, 28, 9, tzinfo=timezone.utc) - timedelta(days=days_ago)
        store.add_post(self.conn, {"url": url, "source": source, "title": title, "summary": summary,
                                   "published": format_datetime(when)})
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
        return build_data.build(self.conn, TODAY, self.deals, self.claims)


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


AUTO = "[auto] player joined Leeds - the rumoured destination"


@pytest.mark.parametrize("notes, expected", [
    ("Signed on deadline day", "2026-07-20"),                                        # hand-written
    (AUTO + ' (move_date 2026-07-11) | "Signed in July 2026"', "2026-07-11"),
    (AUTO + ' (move_date 2026-07) | "Signed in July 2026"', ""),                     # month only
    (AUTO + " | On 17 July 2026, he signed until 30 June 2030.", "2026-07-17"),
    (AUTO + " | In July 2026, he signed a five-year deal.", ""),
    (AUTO + " | He will leave on 30 June 2026, upon the expiry of his contract.", ""),
    (AUTO + " | Released on 1 July 2026, he signed on 9 July 2026.", ""),            # which one?
    (AUTO + " | On 2nd July 2026, he signed.", "2026-07-02"),
    (AUTO + " | Under contract until 30 June 2026, he then signed.", ""),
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
    world.claims = [_report("1", "Paper", "2026-07-10", "talks"),
                    _report("2", "Paper", "2026-07-04", "talks"),
                    _report("2", "Paper", "2026-07-08", "talks"),
                    _report("2", "Club", "2026-07-06", "official", verified="auto"),
                    _report("3", "Paper", "2026-06-20", "advanced")]
    [r] = world.build()["reporters"]
    assert [(c[1], c[0]) for c in r["calls"]] == [("Club Said So", "2026-07-04")] and r["ann"] == 2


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
