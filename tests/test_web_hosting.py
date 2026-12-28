"""web/ is the copy of the site Cloudflare serves. These run the workflow's own commands,
so the daily update cannot quietly stop publishing it."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = (ROOT / ".github/workflows/update-site.yml").read_text(encoding="utf-8")


def _line(start):
    hits = [l.strip() for l in WORKFLOW.splitlines() if l.strip().startswith(start)]
    assert len(hits) == 1, f"expected one '{start}' line, found {hits}"
    return hits[0]


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True).stdout


def _jsonc(text):
    """Parse JSON with comments and trailing commas, leaving anything inside quotes alone."""
    string = r'("(?:\\.|[^"\\])*")'
    text = re.sub(string + r"|//[^\n]*|/\*.*?\*/", lambda m: m[1] or "", text, flags=re.S)
    return json.loads(re.sub(string + r"|,(?=\s*[}\]])", lambda m: m[1] or "", text))


@pytest.mark.skipif(not shutil.which("git"), reason="git not available")
def test_daily_update_copies_both_pages_to_web_and_stages_them(tmp_path):
    copy, add = _line("cp docs/"), _line("git add ")
    assert WORKFLOW.index("site/build_feed.py\n") < WORKFLOW.index(copy) < WORKFLOW.index("git grep -nI") < WORKFLOW.index(add)

    for f in ("ground-truth/deals.csv", "ground-truth/journalist_claims.csv", "scoring/leaderboard.json",
              "docs/index.html", "docs/feed.html", "web/index.html", "web/feed.html"):
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("old", encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "old")

    for page in ("index.html", "feed.html"):
        (tmp_path / "docs" / page).write_text(f"new {page}", encoding="utf-8")
    *sources, dest = copy.split()[1:]
    for s in sources:
        shutil.copy(tmp_path / s, tmp_path / dest)
    _git(tmp_path, *add.split()[1:])

    assert (tmp_path / "web/index.html").read_text(encoding="utf-8") == "new index.html"
    staged = set(_git(tmp_path, "diff", "--cached", "--name-only").split())
    assert staged == {"docs/index.html", "docs/feed.html", "web/index.html", "web/feed.html"}


def test_cloudflare_serves_only_web():
    """Serving any other folder would publish the whole repo. Address settings (workers_dev, routes)
    are deliberately not checked: this suite gates the daily update, and going live must not stop it."""
    text = (ROOT / "wrangler.jsonc").read_text(encoding="utf-8")
    assert _jsonc(text)["assets"]["directory"] == "./web"


def test_settings_file_may_use_any_valid_comment_style():
    """A harmless comment in wrangler.jsonc must never crash this suite and stop the daily update."""
    text = '{ /* a\n b */ "u": "https://x/*y*/", // note, "u": 1\n "l": [1, 2,], }'
    assert _jsonc(text) == {"u": "https://x/*y*/", "l": [1, 2]}


def test_bot_commit_does_not_ask_hosts_to_skip_it():
    """Cloudflare deploys from the bot's commit; a skip marker could freeze the site while the run stays green."""
    message = _line("git commit -m")
    assert "live update" in message
    assert not re.search(r"skip ci|ci skip|no ci|skip actions|actions skip|cf-", message, re.I)


def test_headers_do_not_reach_other_sites_on_the_domain():
    rules = [l for l in (ROOT / "web/_headers").read_text(encoding="utf-8").splitlines() if not l.startswith("#")]
    hsts = [l for l in rules if "Strict-Transport-Security" in l]
    assert len(hsts) == 1 and "includeSubDomains" not in hsts[0]
    assert any("frame-ancestors 'none'" in l for l in rules)


@pytest.mark.skipif(not shutil.which("bash"), reason="bash not available")
def test_a_broken_data_step_warns_but_never_stops_the_daily_update(tmp_path):
    """web/data.js feeds pages nobody can see yet; it must not be able to freeze the live ones."""
    line = _line("python site/build_data.py")
    assert WORKFLOW.index("site/build_feed.py\n") < WORKFLOW.index(line) < WORKFLOW.index(_line("git add "))
    broken = line.replace("python site/build_data.py", "false")
    assert broken != line
    run = subprocess.run(["bash", "-e", "-c", broken + "\necho carried on"], cwd=tmp_path,
                         stdin=subprocess.DEVNULL, capture_output=True, text=True)
    assert run.returncode == 0 and "::warning::" in run.stdout and "carried on" in run.stdout


@pytest.mark.skipif(not shutil.which("git") or not shutil.which("bash"), reason="git or bash not available")
def test_leaked_key_check_sees_files_added_by_this_very_run(tmp_path):
    _git(tmp_path, "init", "-q")
    guard = _line("if git grep").removeprefix("if ").removesuffix("; then")
    look = lambda: subprocess.run(["bash", "-c", guard], cwd=tmp_path, stdin=subprocess.DEVNULL, capture_output=True).returncode
    (tmp_path / "data.js").write_text("nothing here", encoding="utf-8")
    assert look() == 1
    (tmp_path / "data.js").write_text("nvapi" + "-abcdefghijkl", encoding="utf-8")   # split: this file is scanned too
    assert look() == 0
