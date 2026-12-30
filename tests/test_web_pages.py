"""The new design in web/. The daily update runs these before it publishes, so they use fixed data,
never today's. app.js runs in node on a stand-in page that only records what would be drawn."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "site"))

import build_data
from stagemap import STAGE_P

needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node not available")

RUN = r"""
const fs = require("fs"), vm = require("vm"), [web, data, routes, saved, now] = JSON.parse(fs.readFileSync(0, "utf8"));
const out = {}, els = {}, on = {}, store = { ...saved };
const el = s => els[s] ??= { innerHTML: "", dataset: {}, style: {}, scrollLeft: 0, clientWidth: 0, textContent: "", value: "",
  classList: { toggle() {}, contains: () => true, remove() {} }, addEventListener() {}, getBoundingClientRect: () => ({ top: 0, bottom: 0, height: 0 }),
  get lastElementChild() { return { matches: () => false }; } };
const doc = {};
const ctx = vm.createContext({ console, URL, process, doc, location: { hash: "" }, innerWidth: 1000, innerHeight: 800, scrollY: 0, scrollTo() {},
  history: {}, setTimeout() {}, clearTimeout() {}, addEventListener: (k, f) => on[k] = f, localStorage: { getItem: k => store[k] ?? null, setItem: (k, v) => { if (saved.full === true || saved.full === k) throw new Error("full"); store[k] = v; } },
  document: { querySelector: s => s == "nav [aria-current]" ? null : el(s), querySelectorAll: s => /\.(ago|late)$/.test(s) ? [el(s.split(" ").pop())] : [], hidden: false, addEventListener: (k, f) => doc[k] = f } });
vm.runInContext(`Date.now = () => ${Date.parse(now)}`, ctx);
const run = f => vm.runInContext(fs.readFileSync(web + "/" + f, "utf8"), ctx, { filename: f });
const gone = data != null && data.startsWith("without ") ? data.slice(8) : data == null ? "data.js" : "";
if (gone && gone != "data.js") vm.runInContext("const DATA={players:[]}", ctx); else if (!gone) vm.runInContext(data, ctx);
for (const f of ["photos.js", "stories.js"]) if (f != gone) run(f);
if (gone) { try { run("app.js"); } catch (e) { out.error = e.message; } out[""] = el("#m").innerHTML; }
else {
  run("app.js"); el("#dlg").open = false;
  const all = routes || vm.runInContext("['','stories','rumours','clubs','trust','news','done','quiz','calls',...PL.map(p=>'player/'+encodeURIComponent(p.id)),...Object.keys(STORIES).map(s=>'story/'+s),...CLUBS.map(c=>H('club',c.n).slice(2)),...RP.map(r=>H('reporter',r.n).slice(2))]", ctx);
  for (const r of all) { ctx.location.hash = "#/" + r; on.hashchange(); out[r] = el("#m").innerHTML; }
  out.answers = vm.runInContext("deal(); Q = { L: QALL, i: 0, a: [] }; QALL.map((q, i) => { Q.i = i; Q.a[i] = true; return quiz(); }).join('')", ctx);
  el("#q").value = "e"; out.search = vm.runInContext("res(), $('#res').innerHTML", ctx);
  if (saved.act) out.act = vm.runInContext(saved.act, ctx);
  out.foot = el("#ft").innerHTML;
  out.stage = vm.runInContext("Object.fromEntries(Object.entries(STAGE).map(([k,v])=>[k,v[1]]))", ctx);
}
console.log(JSON.stringify(out));
"""


def draw(data, routes=None, saved=None, now="2026-12-28T18:00:00Z", tz="UTC"):
    script = data if data is None or isinstance(data, str) else build_data.script(data)
    r = subprocess.run(["node", "-e", RUN], input=json.dumps([str(WEB), script, routes, saved or {}, now]), capture_output=True,
                       text=True, encoding="utf-8", env={**os.environ, "TZ": tz})
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


def sample(x="", url="https://example.com/a"):
    """Two players, a done deal, a reporter and a story, with `x` added to every piece of outside text."""
    report = lambda day, stage, club: [day, "BBC Sport" + x, "Headline e" + x, stage, url, "BBC Sport" + x, club and club + x]
    return {"updated": "2026-12-28T17:00:00+00:00",
            "windows": [["Winter", "2027-01-01T00:00:00Z", "2027-02-01T23:00:00Z"]],
            "players": [
                {"id": "ann-example", "n": "Ann Example" + x, "from": "Leeds" + x, "to": [["Arsenal" + x, 42], ["Chelsea" + x, 2]],
                 "review": False, "reports": [report("2026-12-27", "talks", "Arsenal"), report("2026-12-20", "denied", "Chelsea"),
                                              report("2026-12-19", "agreement", "Leeds"), report("", "interest", None)]},
                {"id": "bob-example", "n": "Bob Example" + x, "from": "", "to": [[None, 2]], "review": True,
                 "reports": [report("2026-12-01", "denied", None)]}],
            "done": [{"n": "Cy Example" + x, "f": "", "t": "Arsenal" + x, "d": ""},
                     {"n": "Dee Example" + x, "f": "Leeds" + x, "t": "Hull" + x, "d": "2026-08-01"}],
            "reporters": [{"n": "BBC Sport" + x, "hit": 1, "miss": 1, "ann": 1, "calls": [
                ["2026-07-01", "Cy Example" + x, "Leeds" + x, "Arsenal" + x, "talks", 1],
                ["2026-07-01", "Eve Example" + x, "Leeds" + x, "Hull" + x, "medical", 0]]}],
            "news": [{"o": "BBC Sport" + x, "t": "Story e" + x, "u": url, "d": "2026-12-28T09:00Z", "s": "Summary" + x, "k": True}]}


def crowd(x):
    """Enough players with photos to fill the lead, the cards and the wall of faces, all linked with one club."""
    ids = ["ivan-toney", "lewis-hall", "nico-paz", "phil-foden", "jadon-sancho", "alex-scott", "yasin-ayari", "victor-osimhen", "ollie-watkins"]
    data, club = sample(x), "Big Club" + x
    for i, pid in enumerate(ids):
        data["players"].append({
            "id": pid, "n": pid.replace("-", " ").title() + x, "from": "Leeds" + x, "to": [[club, 35]], "review": False,
            "reports": [["2099-01-0%d" % (i + 1), "Jo Reporter" + x, "Headline" + x, "talks", "https://example.com/" + x, "The Paper" + x, club]]})
    data["players"][-1].update({"from": club, "to": [["Hull" + x, 35]]})
    data["done"] += [{"n": "Morgan Rogers" + x, "f": club, "t": "Hull" + x, "d": ""}]
    data["reporters"][0]["calls"].append(["2026-07-02", "Eve Example" + x, "Leeds" + x, club, "talks", 1])
    return data, {"tt-me": json.dumps({"club": club, "had": []})}


def assert_only_text(pages, name_of_case):
    for name, html in pages.items():
        if name == "stage":
            continue
        rest = re.sub(r"<[a-z0-9]+(?:\s+[a-z-]+(?:=\"[^\"<>]*\")?)*\s*/?>|</[a-z0-9]+>", "", html)
        assert "<" not in rest and ">" not in rest, (name_of_case, name, rest[max(0, rest.find("<") - 80):][:200])
        for tag in re.findall(r"<[a-z][^>]*>", html):
            bare = re.sub(r'"[^"]*"', '""', tag)
            assert not re.search(r"\son\w+\s*=", bare) and "src=x" not in bare, (name_of_case, name, tag)


@needs_node
def test_outside_text_is_only_ever_text():
    """A headline, name or link must not be able to add a tag, an attribute or a script."""
    x = """<img src=x onerror=boom()>" onclick="boom()' onfocus='boom()&lt;b&gt;"""
    pages = draw(sample(x))
    assert len(pages) > 15 and "boom()" in pages["rumours"]           # the hostile text really was drawn
    assert_only_text(pages, "words")
    assert not any("&lt;b&gt;" in h.replace("&amp;lt;b&amp;gt;", "") for h in pages.values() if isinstance(h, str))
    data, saved = crowd("""<">'""")                                    # only punctuation, so photos still match
    pages = draw(data, saved=saved)
    home = pages[""]
    assert "your club" in home and "are linked with" in home and 'class="card"' in home      # all really drawn
    assert "p/morgan-rogers.jpg" in pages["done"] and "instead." in pages["answers"]
    assert_only_text(pages, "photos")


@needs_node
def test_every_page_reads_properly_with_gaps_in_the_data():
    for data in (sample(), {**sample(), "players": [], "done": [], "reporters": [], "news": [], "updated": None, "windows": []}):
        for name, html in draw(data).items():
            assert name == "stage" or not re.search(r"undefined|NaN|\[object|null|Invalid Date", html), (name, data["updated"])


@needs_node
def test_data_written_before_this_design_still_draws():
    old = sample()
    del old["windows"]
    for p in old["players"]:
        p["reports"] = [r[:6] for r in p["reports"]]
    assert not re.search(r"undefined|NaN", draw(old)["player/ann-example"])
    assert "Our updates have stopped" in draw(old, [""], now="2027-01-02T10:00:00Z")[""]      # no dates: the stricter limit


@needs_node
def test_page_shows_the_sites_own_chance_and_the_right_club_for_each_report():
    html = draw(sample())["player/ann-example"]
    assert 'data-pc="42" data-a="To join Arsenal" data-b="Our number today"' in html
    assert 'data-pc="35" data-a="Arsenal: talking"' in html and 'data-pc="2" data-a="Chelsea: ruled out"' in html
    assert 'data-pc="" data-a="Staying at Leeds"' in html             # a new contract is no step towards leaving
    assert "“Talking” is the furthest" in html


def player(pid, to, *reports, **more):
    return {"id": pid, "n": pid.replace("-", " ").title(), "from": "Leeds", "to": to, "review": False,
            "reports": [["2026-12-2%d" % (9 - i), "BBC Sport", f"{pid} {stage} {club}", stage, f"https://example.com/{pid}/{i}", "BBC Sport", club]
                        for i, (stage, club) in enumerate(reports)], **more}


@needs_node
def test_a_report_naming_no_club_counts_where_the_builder_counted_it():
    data = sample()
    data["players"] = [player("one-open", [["Arsenal", 80], ["Chelsea", 7]], ("agreement", None), ("denied", "Chelsea"), ("interest", "Arsenal"), loose="Arsenal"),
                       player("two-open", [["Arsenal", 15], ["Chelsea", 15]], ("agreement", None), ("interest", "Chelsea"), ("interest", "Arsenal"), loose=False),
                       player("none-named", [[None, 35]], ("talks", None), loose=None)]
    pages = draw(data)
    assert "“Talking” is the furthest" in pages["player/none-named"]
    assert "“Agreed” is the furthest" in pages["player/one-open"]
    assert "“Interested” is the furthest" in pages["player/two-open"]


@needs_node
def test_a_report_we_did_not_count_never_claims_a_percentage():
    data = sample()
    data["players"] = [player("two-open", [["Arsenal", 15], ["Chelsea", 15]], ("agreement", None), ("medical", "Leeds"), ("interest", "Arsenal"), loose=False, shut=[])]
    html = draw(data)["player/two-open"]
    assert "Agreed, but no club named: not counted" in html and "Medical, but about him staying: not counted" in html
    assert "80% on our scale" not in html and "scale that is 80%" not in html and "scale that is 92%" not in html
    assert "Interested, 15% on our scale" in html


@needs_node
def test_a_move_just_ruled_out_is_never_called_possible():
    data = sample()
    data["players"] = [player("just-off", [["Arsenal", 38]], ("denied", "Arsenal"), ("agreement", "Arsenal"), loose="Arsenal", shut=["Arsenal"])]
    pages = draw(data)
    assert "38%<small>Ruled out" in pages["rumours"] and "Possible" not in pages["rumours"]
    assert "newest report rules it out" in pages["player/just-off"] and "furthest" not in pages["player/just-off"]
    assert "Nothing to call" not in pages[""] and 'id="play"><div class="w in"><span>' in pages[""]      # no quick call on him


@needs_node
def test_calls_on_rumours_that_ended_are_still_listed():
    data = sample()
    data["done"] = [{"n": "Sandro Tonali", "f": "Newcastle United", "t": "Tottenham Hotspur", "d": ""}]
    calls = {"sandro-tonali|Tottenham Hotspur": "y", "sandro-tonali|Arsenal": "n", 'x<b>|<">': "y"}
    html = draw(data, ["calls"], {"tt-calls": json.dumps(calls)})["calls"]
    assert "Nothing yet" not in html and html.count("He signed") == 1 and html.count("No longer in the news") == 1 and html.count("Joined Tottenham Hotspur") == 1
    assert "X&lt;b&gt;" in html and "X<b>" not in html and '<">' not in html


@needs_node
def test_an_old_call_says_what_became_of_him():
    data = sample()
    data["done"] = [{"n": "Morgan Rogers", "f": "Aston Villa", "t": "Chelsea", "d": "2026-12-20"},
                    {"n": "Bad Club", "f": "Leeds", "t": "<i>Hull", "d": ""}]
    data["players"] = [player("nico-paz", [["Chelsea", 15]], ("interest", "Chelsea"), shut=[]),
                       player("phil-foden", [["Chelsea", 40]], ("denied", "Chelsea"), shut=["Chelsea"])]
    calls = {"morgan-rogers|Arsenal": "n", "morgan-rogers|": "y", "nico-paz|Arsenal": "y", "phil-foden|Arsenal": "y", "bad-club|Arsenal": "y"}
    html = draw(data, ["calls"], {"tt-calls": json.dumps(calls)})["calls"]
    assert html.count("Joined Chelsea, 20 Dec") == 2 and html.count("Now linked with Chelsea") == 1 and html.count("Still in the news") == 1
    assert "Joined &lt;i&gt;Hull" in html and "<i>Hull" not in html
    assert "No longer in the news" not in html and "have ended" not in html


@needs_node
def test_a_move_from_an_earlier_window_is_not_the_answer_to_a_newer_call():
    data = sample()
    data["done"] = [{"n": "Morgan Rogers", "f": "Aston Villa", "t": "Chelsea", "d": "", "w": "2026-10-01"}]
    of = lambda call: draw(data, ["calls"], {"tt-calls": json.dumps({"morgan-rogers|" + c: call for c in ("Arsenal", "Chelsea")})})["calls"]
    newer, same = of("y2026-12-20"), of("n2026-10-01")
    assert "Joined Chelsea" not in newer and "He signed" not in newer and newer.count("No longer in the news") == 2 and newer.count("You said yes") == 2
    assert same.count("Joined Chelsea") == 1 and same.count("He signed") == 1 and same.count("You said no") == 2


@needs_node
def test_a_call_is_saved_with_the_day_of_the_report_it_was_made_on():
    act = "setCall('ann-example|Arsenal', 'y'); const one = JSON.stringify(my) + callBtns(byId['ann-example']); setCall('ann-example|Arsenal', 'y'); one + JSON.stringify(my)"
    out = draw(sample(), ["calls"], {"act": act})["act"]
    assert out.startswith('{"ann-example|Arsenal":"y2026-12-27"}') and 'data-v="y" aria-pressed="true"' in out and 'data-v="n" aria-pressed="false"' in out
    assert out.endswith("{}")                                          # the same button again takes it back


@needs_node
def test_every_page_warns_when_the_browser_will_not_save():
    warned = lambda saved: ["won’t let us save" in h for k, h in draw(sample(), None, saved).items() if k not in OUTSIDE_PAGES]
    assert len(warned({"full": True})) > 10 and all(warned({"full": True})) and not any(warned({}))
    act = "setCall('ann-example|Arsenal', 'y'); setCall('ann-example|Chelsea', 'n'); Object.keys(my).length + yours(byId['bob-example'])"
    older = json.dumps({"cy-example|Hull": "y2026-12-01"})             # saved before the browser filled up
    assert draw(sample(), ["calls"], {"full": True, "act": act, "tt-calls": older})["act"] == "3"      # all kept while the page is open, and no claim that they are saved


@needs_node
def test_one_refused_save_does_not_lose_calls_made_in_another_tab():
    act = """localStorage.setItem("tt-calls", '{"other|Tab":"y2026-12-27"}'); setCall("ann-example|Arsenal", "y"); [[...unsaved].join(), localStorage.getItem("tt-calls")].join("|")"""
    refused, kept = draw(sample(), ["calls"], {"full": "tt-me", "act": act})["act"].split("|", 1)
    assert refused == "tt-me" and set(json.loads(kept)) == {"other|Tab", "ann-example|Arsenal"}


@needs_node
def test_the_quiz_score_is_out_of_the_questions_asked():
    act = """const run = (n, right) => { Q = { L: QALL.slice(0, 1).flatMap(q => Array(n).fill(q)), i: n, a: [] }; Q.a = Q.L.map((q, i) => i < right ? q.ok : !q.ok); const page = quiz(); keepBest(); return page + best(); };
      me.best = 3; me.of = 4; [run(10, 7), run(10, 8), run(4, 4), run(10, 10), run(4, 4)].join("|")"""
    out = draw(sample(), ["calls"], {"act": act, "tt-me": json.dumps({"best": 3, "of": 4})})
    assert "Your best is 3 out of 4." in out["calls"]
    worse, better, short, longer, shorter = out["act"].split("|")
    assert "7/10" in worse and "Your best is 3 out of 4." in worse and worse.endswith("3 out of 4")
    assert "8/10" in better and "Your best" not in better and better.endswith("8 out of 10") and short.endswith("4 out of 4")
    assert longer.endswith("10 out of 10") and shorter.endswith("10 out of 10")      # as good, but harder


@needs_node
def test_a_ruled_out_player_never_leads_ahead_of_a_live_one():
    data = sample()
    data["players"] = [player("ivan-toney", [["Arsenal", 40]], ("denied", "Arsenal"), shut=["Arsenal"]),
                       player("no-photo", [["Chelsea", 15]], ("interest", "Chelsea"), shut=[])]
    out = draw(data, [""], {"act": "LEAD.map(p => [p.id, pic(p), off(p)].join()).join(' ')"})["act"]
    assert out == "no-photo,false,false ivan-toney,true,true"


@needs_node
def test_a_headline_full_of_spaces_does_not_hold_up_the_page():
    act = """const at = () => Number(process.hrtime.bigint() / 1000000n), s = at(), x = tidy("a" + " ".repeat(100000) + "b"); JSON.stringify([x, at() - s, tidy("Papers: Toney wanted - Monday's gossip")])"""
    text, ms, label = json.loads(draw(sample(), ["calls"], {"act": act})["act"])
    assert text == "a b" and ms < 1000 and label == "Toney wanted"


@needs_node
def test_a_ruled_out_number_says_so_wherever_it_is_shown():
    data = sample()
    data["players"] = [player("just-off", [["Arsenal", 40]], ("denied", "Arsenal"), ("agreement", "Arsenal"), loose="Arsenal", shut=["Arsenal"]),
                       player("half-off", [["Chelsea", 15], ["Arsenal", 41]], ("interest", "Chelsea"), ("denied", "Arsenal"), loose="Chelsea", shut=["Arsenal"])]
    pages = {k: v for k, v in draw(data, None, {"tt-me": json.dumps({"club": "Arsenal"})}).items() if isinstance(v, str)}
    seen = 0
    for name, html in pages.items():
        for m in re.finditer(r"(?<![\w:])4[01]%", html):
            seen += 1
            assert re.search("ruled out|rules it out", html[max(0, m.start() - 160):m.end() + 110], re.I), (name, html[m.start() - 60:m.end() + 110])
    assert seen >= 8
    assert "Will Off join Arsenal" in pages["player/just-off"] and "Will Off join Chelsea" in pages["player/half-off"]
    assert "15%, ruled out" not in "".join(pages.values())


@needs_node
def test_club_summary_goes_by_reported_stages_and_leaves_out_players_we_doubt():
    data, ids = sample(), ["ivan-toney", "lewis-hall", "nico-paz", "phil-foden", "jadon-sancho"]
    data["players"] = [player(i, [["Arsenal", 25]], ("interest", "Arsenal"), *([("talks", "Arsenal")] if i == ids[0] else [])) for i in ids]
    data["players"][1]["review"] = True
    pages = draw(data, saved={"tt-me": json.dumps({"club": "Arsenal"})})
    assert "Arsenal are linked with 4 players" in pages[""] and "One has got as far as talks" in pages[""]
    assert "We’re checking this one" in pages[""] and pages["club/Arsenal"].count(">Checking<") == 1


@needs_node
def test_a_club_page_lists_only_reports_about_that_club():
    data = sample()
    data["players"] = [player("antonio-nusa", [["Arsenal", 15], ["Chelsea", 15]], ("interest", "Arsenal"), ("interest", "Chelsea"))]
    pages = draw(data)
    assert "nusa interest Chelsea" in pages["club/Chelsea"] and "nusa interest Arsenal" not in pages["club/Chelsea"]
    assert "nusa interest Arsenal" in pages["club/Leeds"] and "nusa interest Chelsea" in pages["club/Leeds"]


@needs_node
def test_saved_calls_and_club_survive_a_new_favourite_and_a_new_spelling():
    data = sample()
    data["players"] = [player("antonio-nusa", [["Chelsea", 35], ["AS Monaco", 15]], ("talks", "Chelsea"), ("interest", "AS Monaco"))]
    data["aka"] = {"Monaco": "AS Monaco"}
    saved = {"tt-me": json.dumps({"club": "Monaco"}), "tt-calls": json.dumps({"antonio-nusa|Monaco": "y"})}
    pages = draw(data, ["calls", "club/Monaco"], saved)
    assert "AS Monaco, your club" in pages["calls"] and "1 call on live rumours" in pages["calls"]
    assert "Leeds to AS Monaco" in pages["calls"] and "<h1>AS Monaco</h1>" in pages["club/Monaco"]
    data["players"].append(player("nico-paz", [["Dundee", 15]], ("interest", "Dundee")))
    assert "Dundee United, your club" in draw(data, ["calls"], {"tt-me": json.dumps({"club": "Dundee United"})})["calls"]


@needs_node
def test_new_reports_are_the_ones_this_reader_has_not_had():
    data = sample()
    data["players"] = [player("nico-paz", [["Arsenal", 15]], ("interest", "Arsenal"), ("interest", "Arsenal"))]
    had = ["nico-paz|https://example.com/nico-paz/0"]          # the other one carries an older date
    assert "1 new report since" in draw(data, saved={"tt-me": json.dumps({"had": had})})[""]
    assert "Nothing new since" in draw(data, saved={"tt-me": json.dumps({"had": had + ["nico-paz|https://example.com/nico-paz/1"]})})[""]


OUTSIDE_PAGES = ("stage", "search", "answers", "act", "foot")


@needs_node
@pytest.mark.parametrize("updated, now, warning", [
    ("2026-12-28T17:00:00+00:00", "2026-12-31T17:00:00Z", ""),                                   # no window: twice a week is normal
    ("2026-12-28T17:00:00+00:00", "2027-01-02T18:00:00Z", "5 days old. Our updates have stopped"),
    ("2026-12-10T17:00:00+00:00", "2026-12-15T18:00:00Z", "5 days old. Our updates have stopped"),
    ("2026-12-30T14:00:00+00:00", "2027-01-01T01:00:00Z", ""),                                  # a window's limit starts when it opens
    ("2026-12-30T14:00:00+00:00", "2027-01-02T07:00:00Z", "2 days old. Our updates have stopped"),
    ("2027-01-10T17:00:00+00:00", "2027-01-11T22:30:00Z", ""),                                  # a slow day, not an outage
    ("2027-01-10T17:00:00+00:00", "2027-01-11T23:30:00Z", "30 hours old. Our updates are running late"),
    ("2027-01-10T17:00:00+00:00", "2027-01-12T17:30:00Z", "2 days old. Our updates have stopped")])
def test_every_page_says_when_the_updates_are_late(updated, now, warning):
    """30 hours in a window, 120 outside one."""
    drawn = draw({**sample(), "updated": updated}, now=now)
    pages = {k: v for k, v in drawn.items() if k not in OUTSIDE_PAGES}
    assert len(pages) > 10 and all(h.startswith('<p class="w old late">These numbers') == bool(warning) and warning in h for h in pages.values())
    assert (f"Our number on {int(updated[8:10])} " if warning else "Our number today") in pages["player/ann-example"]


@needs_node
@pytest.mark.parametrize("now, tz, line", [
    ("2026-12-28T17:20:00Z", "UTC", "Updated less than an hour ago (28 December, 17:00"),
    ("2026-12-28T18:00:00Z", "UTC", "Updated 1 hour ago (28 December, 17:00"),
    ("2026-12-29T10:59:00Z", "Asia/Kolkata", "Updated 17 hours ago (28 December, 22:30"),    # the reader's own clock
    ("2026-12-31T17:00:00Z", "UTC", "Updated 3 days ago (28 December, 17:00"),
    ("2026-12-28T16:50:00Z", "UTC", "Updated less than an hour ago (28 December, 17:00")])         # a reader's clock that runs slow
def test_the_reader_can_see_when_the_site_was_last_updated(now, tz, line):
    drawn = draw(sample(), now=now, tz=tz)
    for where in ("foot", "", "rumours"):                                                  # the foot is on every page
        assert re.search(re.escape(line) + r" [A-Z][\w+:]*\)", drawn[where]), where        # any name for the time zone will do
    assert "Updated" not in draw({**sample(), "updated": None}, [""])["foot"]


@needs_node
def test_a_tab_left_open_does_not_call_old_numbers_new():
    """Back at the tab, or on another page of the site, the age is worked out again."""
    act = """const at = (h, hidden) => { Date.now = () => Date.parse(DATA.updated) + h * 36e5; document.hidden = hidden; doc.visibilitychange(); return [$$(".ago")[0].textContent, $$(".late")[0].textContent, $("#m").innerHTML.includes("These numbers"), OURS]; };
      const seen = [at(3), at(29), at(31), at(33), at(34, true)]; Date.now = () => Date.parse(DATA.updated) + 60 * 36e5; draw();
      JSON.stringify([...seen, [$("#m").innerHTML.includes("These numbers are 2 days old"), $$(".ago")[0].textContent]])"""
    data = {**sample(), "updated": "2027-01-10T17:00:00+00:00"}
    three, slow, late, later, away, moved = json.loads(draw(data, [""], {"act": act}, now="2027-01-10T18:00:00Z")["act"])
    assert three[0].startswith("Updated 3 hours ago (") and three[1:] == ["", False, "Our number today"]
    assert slow[0].startswith("Updated 29 hours ago (") and slow[2] is False
    assert "31 hours old" in late[1] and late[2:] == [True, "Our number on 10 Jan"]
    assert "33 hours old" in later[1] and away == later                              # a tab nobody can see is left alone
    assert moved[0] and moved[1].startswith("Updated 2 days ago (")


@needs_node
def test_a_late_number_carries_the_same_date_as_the_foot():
    data = {**sample(), "updated": "2027-01-10T22:15:00+00:00"}
    drawn = draw(data, now="2027-01-12T06:00:00Z", tz="Asia/Kolkata")
    assert "(11 January, 03:45 " in drawn["foot"] and "Our number on 11 Jan" in drawn["player/ann-example"]


@needs_node
def test_scale_matches_the_one_the_site_scores_with():
    assert draw(sample())["stage"] == {k: round(v * 100) for k, v in STAGE_P.items()}


@needs_node
@pytest.mark.parametrize("route", ["club/constructor", "constructor", "player/__proto__", "story/toString", "club/%E0%A4%A", "nope/nope"])
def test_a_strange_address_still_shows_a_page(route):
    assert "<h1>" in draw(sample(), [route])[route]


@needs_node
@pytest.mark.parametrize("missing", [None, "without photos.js", "without stories.js"])
def test_missing_data_file_says_so_instead_of_a_blank_page(missing):
    out = draw(missing)
    assert out["error"] == "a data file is missing" and "Back soon" in out[""]


@needs_node
def test_a_shared_name_gets_a_photo_only_with_the_right_club():
    data = sample()
    data["done"] = [{"n": "Éderson", "f": "Atalanta", "t": "Manchester United", "d": ""}]
    assert "p/ederson.jpg" in draw(data, ["done"])["done"]
    data["done"][0].update(f="Fenerbahce", t="Hull")
    assert "p/ederson.jpg" not in draw(data, ["done"])["done"]


def test_every_photo_has_both_files_and_a_credit():
    rows = re.findall(r'^  "([a-z-]+)": (\[.*\]),$', (WEB / "photos.js").read_text(encoding="utf-8"), re.M)
    ids = {i for i, _ in rows}
    assert len(ids) == len(rows) > 40
    assert ids == {p.stem for p in (WEB / "p").glob("*.jpg")} == {p.stem for p in (WEB / "f").glob("*.jpg")}
    licences = re.search(r"const LICENCE = (\{.*?\});", (WEB / "app.js").read_text(encoding="utf-8"))[1]
    assert all(json.loads(r)[1] and f'"{json.loads(r)[2]}":' in licences for _, r in rows)


def test_no_code_lives_inside_a_page_and_the_headers_forbid_it():
    csp = next(l for l in (WEB / "_headers").read_text(encoding="utf-8").splitlines() if "Content-Security-Policy" in l)
    assert re.search(r"script-src 'self';", csp) and re.search(r"style-src 'self' ", csp)
    for page in WEB.glob("*.html"):
        html = page.read_text(encoding="utf-8")
        assert not re.search(r"<script(?! src=\"[a-z]+\.js\"></script>)|\son[a-z]+=|javascript:", html), page.name
        for f in re.findall(r'(?:src|href)="([\w./]+\.(?:js|css))"', html):
            assert (WEB / f).exists(), f


def test_old_feed_links_lead_to_the_rumours():
    assert 'content="0;url=./#/rumours"' in (WEB / "feed.html").read_text(encoding="utf-8")
