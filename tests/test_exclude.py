"""Exclusion-filter tests — keep managers + women's football out of the player feed.

The FALSE-POSITIVE cases are the real gate: this filter runs pre-extraction and
marks the post seen, so dropping a genuine player transfer is unrecoverable.
Recall is best-effort and we assert the known gap honestly (an unmarked women's
transfer reads like a men's one and is NOT caught).
"""
from ingest.exclude import is_non_player, is_known_non_player


def test_known_non_player_denylist():
    """Backstop for confirmed non-targets the text filter can't catch from a headline:
    managers ('McInnes leaves Hearts for Rangers' names no role) AND women's players
    ('Beth Mead to Man City' carries no 'Women'/'WSL' token). Matched by name,
    accent/case-insensitive."""
    assert is_known_non_player("Derek McInnes")
    assert is_known_non_player("derek mcinnes")     # case-insensitive
    assert is_known_non_player("Beth Mead")         # women's player, no token in name
    assert is_known_non_player("Mapi León")         # accent-insensitive
    assert is_known_non_player("Feldt")             # rugby-league residue from old feed
    assert is_known_non_player("Xabi Alonso")       # Chelsea head coach, leaked to the live feed
    assert not is_known_non_player("Alexander Isak")
    assert not is_known_non_player("Éderson")        # legit men's deal must survive
    assert not is_known_non_player("")


def test_manager_name_matches_extracted_player_not_raw_text():
    """The live leak (deals.csv id 272): a manager-TENURE headline carries no appointment
    verb, so only the name backstop can catch it -- but it must catch it on the EXTRACTED
    PLAYER, never by scanning raw text.

    Both headlines below are verbatim from ground-truth/journalist_claims.csv. The second
    is a genuine XHAKA transfer claim that merely names the Chelsea manager; substring-
    scanning manager names in raw text would drop it permanently (posts are marked seen,
    so the drop is unrecoverable). Same trap the _MANAGER regex documents for the bare
    word 'manager'."""
    # Caught: the extractor pulled Alonso out as the "player" of deal 272.
    assert is_known_non_player("Xabi Alonso")

    # NOT caught by the raw-text scan -- these are real claims about OTHER players.
    for h in [
        "Chelsea interested in signing Xhaka to reunite midfielder with Xabi Alonso",
        "Gittens keen to impress 'world-class' Alonso",
        "Chelsea paid Aston Villa £117m for Morgan Rogers. Is he the right fit?",
    ]:
        excluded, reason = is_non_player(h)
        assert not excluded, f"FALSE POSITIVE — real transfer dropped: {h!r} ({reason})"


def test_womens_and_other_sport_names_still_text_scanned():
    """Splitting managers out of the text scan must NOT weaken the women's/other-sport
    backstop, where a headline naming the person really is about that person."""
    assert is_non_player("Beth Mead describes moving to Manchester City as a no-brainer")[0]
    assert is_non_player("Feldt stars again for St Helens")[0]


# --- managers / coaching staff: MUST be excluded ---------------------------------
def test_manager_appointments_excluded():
    headlines = [
        "Rangers appoint Derek McInnes as manager",          # the bug that started this
        "Tottenham name new head coach ahead of the window",
        "Club legend returns to the dugout as caretaker boss",
        "Bayern sack manager after poor run",
        "Forest appoint new sporting director",
        "Interim manager takes charge for the derby",
    ]
    for h in headlines:
        excluded, reason = is_non_player(h)
        assert excluded, f"manager headline not excluded: {h!r}"
        assert "manager" in reason or "coaching" in reason


# --- women's football: explicit cases MUST be excluded ---------------------------
def test_womens_football_explicit_excluded():
    headlines = [
        "Arsenal Women sign striker from Chelsea",
        "WSL champions complete double swoop",
        "NWSL side land USWNT defender",
        "Lyon Féminines confirm marquee arrival",
        "London City Lionesses poised to sign Mary Earps",     # 'Lionesses' token
        "OL Lyonnes confirm Caroline Weir extension",          # 'Lyonnes' token
    ]
    for h in headlines:
        excluded, reason = is_non_player(h)
        assert excluded, f"women's headline not excluded: {h!r}"
        assert "women" in reason


# --- women's players with NO token (the Beth Mead leak): caught by name backstop ---
def test_womens_player_name_excluded_pre_extraction():
    """The headline reads exactly like a men's transfer (no 'Women'/'WSL' token), so
    only the name catches it. This must fire in is_non_player (pre-extraction), not
    just at bridge time, so it never costs a NIM token."""
    headlines = [
        "Beth Mead describes moving to Manchester City as a no-brainer",
        "Mary Earps joins Paris Saint-Germain",
        "Mapi León set for Chelsea switch",          # accented name in raw text
    ]
    for h in headlines:
        excluded, reason = is_non_player(h)
        assert excluded, f"women's-player headline not excluded: {h!r}"
        assert "women" in reason


# --- other sports leaking from a mixed feed: MUST be excluded ---------------------
def test_non_football_sports_excluded():
    headlines = [
        "Hull KR claim dominant win over Leigh Leopards in rugby league",
        "England predictably beaten at the Oval in the cricket",
        "Littler eases through at the darts",
        "Mercedes top the timesheets at the grand prix",
    ]
    for h in headlines:
        excluded, reason = is_non_player(h)
        assert excluded, f"non-football headline not excluded: {h!r}"
        assert "football" in reason


# --- the gate: real PLAYER transfers MUST NOT be excluded ------------------------
def test_player_transfers_not_excluded():
    headlines = [
        "Isak to Liverpool, here we go!",
        "Arsenal sign Viktor Gyokeres from Sporting for £55m",
        "Ibrahima Konaté signs for Real Madrid on a four-year contract",
        "Medical booked: Mbappé completes move to Real Madrid",
        "Done deal: striker joins on a free transfer",
        "Defender agrees personal terms ahead of switch",
        # the regression that started this fix: real transfers routinely NAME the
        # manager/boss. Bare-word matching dropped all of these.
        "Arsenal manager Mikel Arteta wants Martín Zubimendi this summer",
        "Liverpool boss confirms interest in the Newcastle striker",
        "Pep Guardiola's side eye a new midfielder as the window opens",
        "Manager keen: United push to wrap up the defender",
        "Real Madrid head coach happy with the squad but wants one signing",
        # sport-word backstop must not eat real men's transfers that mention an
        # FP-prone token in a football context (the collisions we deliberately excluded).
        "Rugby Town's striker linked with a Premier League move",   # 'Rugby' the place
        "Everton eye a defender ahead of their Boxing Day clash",   # 'Boxing' Day
        "AFC Wimbledon complete the signing of a free-agent keeper",
    ]
    for h in headlines:
        excluded, reason = is_non_player(h)
        assert not excluded, f"FALSE POSITIVE — real transfer dropped: {h!r} ({reason})"


def test_empty_text_is_not_excluded():
    # No evidence to judge on -> let the extractor decide, don't drop.
    assert is_non_player("")[0] is False
    assert is_non_player(None)[0] is False


def test_known_recall_gap_is_documented():
    """Honest limitation: an unmarked women's transfer for a player NOT on the denylist
    reads exactly like a men's one (no 'Women'/'WSL'/role token), so the keyword+name
    filter still CANNOT catch it. This asserts the residual gap on purpose — WS3's
    model `competition_gender` field is what finally closes it. (A famous name like
    Earps IS now caught — see test_womens_player_name_excluded_pre_extraction.)"""
    excluded, _ = is_non_player("Bompastor's uncapped teenager joins on a free")
    assert excluded is False  # documents the miss, not an endorsement of it


def test_every_denylist_key_is_stored_in_normalized_form():
    """A key that is not already normalized can NEVER match, because lookups go
    through _norm_name first. Two entries were silently dead this way
    ("aggie beever-jones", "lexi lloyd-smith" -- the hyphen normalizes to a space),
    so the names they were added to catch were never actually filtered."""
    from ingest.exclude import _KNOWN_NON_PLAYERS, _norm_name
    bad = sorted(k for k in _KNOWN_NON_PLAYERS if _norm_name(k) != k)
    assert not bad, f"denylist keys that can never match: {bad}"


def test_hyphenated_and_apostrophe_names_are_caught():
    from ingest.exclude import is_known_non_player
    assert is_known_non_player("Lexi Lloyd-Smith")
    assert is_known_non_player("Aggie Beever-Jones")
    assert is_known_non_player("Denise O'Sullivan")
    assert not is_known_non_player("Yan Diomande")


def test_2026_12_28_audit_names_are_not_player_transfers():
    from ingest.exclude import is_known_non_player
    for n in ("Mauricio Pochettino", "Fabian Hürzeler", "Eddie Howe", "Vitor Matos",
              "Graeme Souness", "Carla Ward", "Akane Okuma"):
        assert is_known_non_player(n), n
