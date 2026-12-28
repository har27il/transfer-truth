#!/usr/bin/env python3
"""
SQLite store for ingested posts + extracted claims (stdlib sqlite3, no install).

Two tables:
  posts  — every raw post we've seen. `url` is the PRIMARY KEY, so re-ingesting the
           same feed item is a no-op: dedup is a UNIQUE-constraint, not custom logic.
  claims — one structured transfer claim per (post, deal). `deal_key` clusters claims
           by player (see cluster.py) so the same deal from many sources lines up.

Machine state only — this DB is gitignored. The curated ground-truth CSVs stay the
hand-verified source of truth; ingested claims are proposals until promoted.
"""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "ingest" / "ingest.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    url        TEXT PRIMARY KEY,
    source     TEXT NOT NULL,
    title      TEXT,
    summary    TEXT,
    published  TEXT,
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claims (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    post_url             TEXT NOT NULL REFERENCES posts(url),
    deal_key             TEXT NOT NULL,
    player               TEXT,
    from_club            TEXT,
    to_club              TEXT,
    stage                TEXT,
    implied_p            REAL,
    source_name          TEXT,
    source_identifiable  INTEGER,
    direction_confidence REAL,
    fee_eur              INTEGER,
    claim_date           TEXT,
    created_at           TEXT NOT NULL,
    UNIQUE(post_url, deal_key)
);
CREATE INDEX IF NOT EXISTS idx_claims_deal ON claims(deal_key);
CREATE TABLE IF NOT EXISTS extract_failures (
    url      TEXT PRIMARY KEY,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dispositions (
    url     TEXT PRIMARY KEY,
    verdict TEXT NOT NULL,
    at      TEXT NOT NULL
);
"""

# A post whose extraction failed (parse error / API exception) is RELEASED for
# retry up to this many times: its posts row is deleted so the next run's URL
# dedup re-admits it. After the cap it stays "seen" (a poison post can't loop
# forever). Separate table so the cached DB migrates via CREATE IF NOT EXISTS —
# no ALTER on the posts schema.
MAX_EXTRACT_ATTEMPTS = 3

# meta key: ISO timestamp of the last HEALTHY ingest run (set by pipeline.run,
# read by site/build_feed.py to show visitors "data as of ..." + a stale badge).
LAST_INGEST_KEY = "last_ingest_success"


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path=DEFAULT_DB):
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def scratch_copy(conn):
    """An in-memory copy, for previews that must not change the real store."""
    mem = connect(":memory:")
    conn.commit()
    conn.backup(mem)
    return mem


def add_post(conn, post):
    """Insert a post. Returns True if NEW, False if already seen (dedup on url)."""
    cur = conn.execute(
        "INSERT OR IGNORE INTO posts(url, source, title, summary, published, fetched_at) "
        "VALUES (:url, :source, :title, :summary, :published, :fetched_at)",
        {"url": post["url"], "source": post.get("source", ""),
         "title": post.get("title", ""), "summary": post.get("summary", ""),
         "published": post.get("published", ""), "fetched_at": _now()},
    )
    conn.commit()
    return cur.rowcount == 1


def add_claim(conn, claim):
    """Insert a claim (one per post+deal). Returns the row id, or None if duplicate."""
    cur = conn.execute(
        "INSERT OR IGNORE INTO claims(post_url, deal_key, player, from_club, to_club, "
        "stage, implied_p, source_name, source_identifiable, direction_confidence, "
        "fee_eur, claim_date, created_at) VALUES (:post_url, :deal_key, :player, "
        ":from_club, :to_club, :stage, :implied_p, :source_name, :source_identifiable, "
        ":direction_confidence, :fee_eur, :claim_date, :created_at)",
        {**{"created_at": _now()}, **claim},
    )
    conn.commit()
    return cur.lastrowid if cur.rowcount == 1 else None


def release_failed_post(conn, url):
    """Extraction failed for this post: count the attempt. Below the cap the
    post stays RETRYABLE — the pipeline's dedup re-admits it next run via
    should_retry (self-healing instead of alert-and-lose, June 25 post-mortem).
    The posts row is deliberately PRESERVED: for anything no longer in the RSS
    feeds it is the only copy of the headline, so deleting it would turn a
    transient failure (e.g. a 429 storm) into permanent data loss.
    Returns True if the post remains retryable, False once the cap is hit."""
    row = conn.execute("SELECT attempts FROM extract_failures WHERE url = ?",
                       (url,)).fetchone()
    attempts = (row["attempts"] if row else 0) + 1
    conn.execute(
        "INSERT INTO extract_failures(url, attempts, last_at) VALUES (?, ?, ?) "
        "ON CONFLICT(url) DO UPDATE SET attempts = ?, last_at = ?",
        (url, attempts, _now(), attempts, _now()))
    conn.commit()
    return attempts < MAX_EXTRACT_ATTEMPTS


def should_retry(conn, url):
    """True when this already-seen post has a pending failure below the retry
    cap — the pipeline treats it as new again instead of a dedup skip."""
    row = conn.execute("SELECT attempts FROM extract_failures WHERE url = ?",
                       (url,)).fetchone()
    return row is not None and row["attempts"] < MAX_EXTRACT_ATTEMPTS


def mark_for_retry(conn, urls):
    """Explicitly queue already-seen posts for re-extraction (backfill). Resets
    any failure history so the retry cap can't block a deliberate recovery."""
    for url in urls:
        conn.execute(
            "INSERT INTO extract_failures(url, attempts, last_at) VALUES (?, 0, ?) "
            "ON CONFLICT(url) DO UPDATE SET attempts = 0, last_at = ?",
            (url, _now(), _now()))
    conn.commit()


def clear_failure(conn, url):
    """Extraction finally succeeded: forget the failure history."""
    conn.execute("DELETE FROM extract_failures WHERE url = ?", (url,))
    conn.commit()


def record_disposition(conn, url, verdict):
    """Record the extraction VERDICT for a processed post (claim / non_transfer /
    low_conf / no_player). Without this, 'examined and found non-transfer' is
    indistinguishable from 'never examined' — which made the backfill re-chew
    the same claim-less batch forever (2026-07-05). Parse failures deliberately
    get NO disposition: they must stay eligible for retry/backfill."""
    conn.execute(
        "INSERT INTO dispositions(url, verdict, at) VALUES (?, ?, ?) "
        "ON CONFLICT(url) DO UPDATE SET verdict = ?, at = ?",
        (url, verdict, _now(), verdict, _now()))
    conn.commit()


def set_meta(conn, key, value):
    conn.execute("INSERT INTO meta(key, value) VALUES (?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET value = ?", (key, value, value))
    conn.commit()


def get_meta(conn, key):
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def _post_text(title, summary):
    # Joined exactly as ingest.pipeline joins them before its filters + the extraction call.
    return " ".join(filter(None, [title, summary]))


def post_text(conn, url):
    """The raw text (title + summary) of one stored post, or None if it isn't stored."""
    row = conn.execute("SELECT title, summary FROM posts WHERE url = ?", (url,)).fetchone()
    return _post_text(row["title"], row["summary"]) if row else None


def post_texts(conn):
    """post url -> raw text for every post that produced a claim. Lets a read-time filter
    re-judge claims cached BEFORE the filter existed (ingest.retro) -- the cached DB is
    never re-extracted, so nothing else would ever clear them."""
    return {r["url"]: _post_text(r["title"], r["summary"]) for r in conn.execute(
        "SELECT url, title, summary FROM posts WHERE url IN (SELECT post_url FROM claims)")}


def claims_for_deal(conn, deal_key):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM claims WHERE deal_key = ? ORDER BY claim_date", (deal_key,))]


def move_claim(conn, claim_id, deal_key, player):
    """Re-key one claim. If the same post already has a claim there, the old one is dropped
    (UNIQUE(post_url, deal_key)) rather than left behind under the wrong key."""
    cur = conn.execute("UPDATE OR IGNORE claims SET deal_key = ?, player = ? WHERE id = ?",
                       (deal_key, player, claim_id))
    if not cur.rowcount:
        conn.execute("DELETE FROM claims WHERE id = ?", (claim_id,))
    conn.commit()


def deal_keys(conn):
    return [r["deal_key"] for r in conn.execute(
        "SELECT DISTINCT deal_key FROM claims ORDER BY deal_key")]


def counts(conn):
    return {
        "posts": conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0],
        "claims": conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0],
        "deals": conn.execute("SELECT COUNT(DISTINCT deal_key) FROM claims").fetchone()[0],
    }
