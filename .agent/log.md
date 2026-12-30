# Agent log

One entry per task: date, commit, what changed, how it was verified.

## 2026-11-15 — e4a0045 (+ a wording fix in the commit after this log's) — README matches how the project runs today

- **Changed:** README.md only. Automation now describes `update-site.yml` and
  `golden-eval.yml` (it named `outcomes.yml`, which no longer exists, and said
  "manual-run only"); dropped the stale "38 tests" count; noted that the build
  commands overwrite tracked `docs/` pages and that a fresh clone's feed is demo data.
- **Verified:** a one-off script that checks every path the README names exists:
  on main 885d1de, 26 of 27 (MISSING `.github/workflows/outcomes.yml`), exit 1;
  on this branch, 30 of 30, exit 0. `pytest -q`: 222 passed, 3 skipped on both.
  The README's commands (score.py, build_leaderboard.py, build_feed.py) ran
  with exit 0 on a throwaway copy of main; the feed built as DEMO, as the README now says.
- **Not proven:** that the README reads clearly to a newcomer.

## 2026-11-22 — c70aa77 — Dependabot alerts, security updates, monthly grouped config

- **Changed:** repo settings (live at once): Dependabot alerts and security updates
  turned on. `.github/dependabot.yml` (live once on main): monthly, one group each
  for pip and github-actions; ignore rules mirror the caps in requirements.txt.
- **Verified:** settings read back with gh, before -> after: vulnerability-alerts
  404 -> 204, automated-security-fixes enabled false -> true (paused false),
  dependabot/alerts 403 -> 200. A one-off config check (schema, grouping, every
  published stable release against the caps) exits 1 without the file and on 4 broken
  copies, 0 with it. `pytest -q`: 222 passed, 3 skipped.
- **Known gap:** requirements.txt has ranges and no lockfile, so GitHub records the
  Python packages without versions. The ranges admit versions with published
  advisories (langsmith <0.8.18, pytest <9.0.3) and 0 alerts were raised; Dependabot
  source also refuses pip security-update PRs without a known version. The 35
  packages the 2026-11-19 cron run installed had no advisories when queried.
- **Not proven:** that Dependabot accepts the file or opens a PR (needs main).
  Dependabot PRs run no tests; actions/cache bumps need a cache-restore check,
  because ingest.db lives only in that cache.
- **Review fixes:** d47c826 added `.python-version`, because without it Dependabot
  resolves for Python 3.15 (seen in run 45015006815, job 137185363244) and could set
  floors the 3.12 cron can't install; it also corrected comments in dependabot.yml
  and requirements.txt. Its value, 3.12.16, was wrong: Dependabot's bundled pyenv
  (v2.6.16) doesn't list it, so Dependabot ignores it, and the check for it passed
  falsely by reading the wrong list. 4a3f25f sets 3.12.12 and corrects three
  comments in dependabot.yml. The corrected check replays that pyenv list: no file
  and 3.12.16 -> 3.15.2 (fail), 3.12.12 -> 3.12.16 (pass). After merge, the first
  pip job's log must say "Dependabot is using Python version '3.12.16'".
- **Cron unaffected (checked before push):** main and branch give the same test
  result, byte-identical offline score/leaderboard/feed output and the same
  Linux/3.12 install set; no workflow, code or bot-committed file changes.
- **Undo:** `gh api -X DELETE` on the repo's automated-security-fixes, then
  vulnerability-alerts; revert the PR merge commit for the files.

## 2026-12-28: January window repair (branch `fix/january-window`, local only)
- **Why:** nemotron-3-ultra went 404 on 2026-12-24, so every run since 12-21 failed and
  the site froze at 17 Dec. Autumn rumours were also filed under summer 2026.
- **Changed:** merged `feat/scoring-and-windows` (window filing, retrospective filter,
  resolver evidence dates, scoop bonus out of the ranking); model is now
  qwen/qwen4-35b-a3b; `bridge.refile_windows` repairs stored claims; club-name matching
  ("Celtic F.C.", short names); six managers/ex-players and one women's player excluded;
  resolver timeout and a 10-minute budget; daily cron; golden eval limit 30 min.
- **Review fixes:** refiling treats "Bloggs" and "Joe Bloggs" as one player, in the store
  or the ledger; dry run previews on a copy; the resolve step goes red when most lookups
  fail; the stale badge appears after 48h while a window is open (120h otherwise).
  Second review: a short-name ledger row follows its claims; a summer claim only
  journalist_claims.csv remembers keeps the summer deal; lookups run in random order.
  Independent review (fresh tab, c94a2b2): a winter deal is settled only by a move dated
  inside the window; deals that never reached the model don't count towards its failure
  rate; the prompt states the window's real dates; present-tense bids beat an old near
  miss; summer-settled deals stay off the feed in January; backfill tests use a fixed date.
  Closed without a fix: finding 5 (2 players held "under review", display only), because
  test_verified_current_club_comes_only_from_trusted_completed_moves requires it.
- **Verified:** `pytest -q` 355 passed, 4 skipped. Each new guard removed in turn: 26 of
  26 caught. Bridge rehearsed twice on copies of the committed data: 59 claims refiled,
  second run 0, all verified=YES rows unchanged. Qwen eval run 52289378910: 89% / 98%.
- **Not proven:** that eval used main's prompt and 2048 tokens; this branch changes both,
  so golden-eval must pass again after the push. The real ingest.db exists only in the
  Actions cache, so the first live run is the first real refile.
- **Also since the last entry:** #5 (actions checkout v7, setup-python v7, cache v6), #6
  and #7 (Python floors) were merged.
- **Re-check of the review fixes (same fresh tab, c94a2b2..5cf3c36, read only):** no
  important finding. Two small gaps left open on purpose: a live headline that also
  describes an old near miss ("Chelsea bid for striker they nearly signed in 2023") is
  still dropped, but logged, and recoverable by backfill once the rule is fixed; a full Wikipedia outage leaves
  deals unknown and exits 0. golden-eval does not cover the resolver prompt, so read the
  first live run's resolve log.
- **PR #8, CodeRabbit:** fixed both Majors and one Minor, each with a test that failed
  first. A duplicate summer row holding a report only the ledger remembers is kept, so the
  report is not pruned; posts the filters drop no longer block a backfill; a model date of
  "9999-12" no longer crashes the resolver. 359 passed, 4 skipped; 6 of 6 guards caught.
  Left for a follow-up: the other Minors and Sonar's exact-float check in engine/golden.py
  (safe there: the value is a count divided by itself).

## 2026-12-28: private Cloudflare test site, step 1 (branch feat/cloudflare-hosting, 6e9cd0a, b51658e)

- **Changed:** the daily update also copies both pages to `web/` and commits them;
  `wrangler.jsonc` and `web/_headers` let Cloudflare serve that folder. `docs/` and GitHub
  Pages are unchanged. `workers_dev` stays false (no address) until the Access login is on.
  Bot commits lost their skip marker, which Cloudflare may honour.
- **Verified:** `pytest -q` 363 passed, 4 skipped. 6 guards removed in turn, 6 caught. Both
  pages checked in Chrome with the headers on at 1707 and 390 px: links, dark mode and
  fonts work, no console errors. Rebuild, copy, secret check and commit rehearsed in a
  throwaway clone. /code-review: 2 findings, both fixed. /security-review: none.
- **Not proven:** that Cloudflare deploys the bot's commits (needs the real setup). The
  push step was not rehearsed; it did not change.
- **Independent review (fresh tab, dca9485):** 1 important finding, fixed: a test required
  "no address yet", so switching the address on would have failed the daily update's test
  gate. Address settings are no longer tested; serving only `web/` still is.
- **PR #9, CodeRabbit:** 2 Minors. Fixed: an inline comment in `wrangler.jsonc` crashed a test,
  which would have stopped the daily update (364 passed after). Left for its own PR, already on
  main: `countdown_js()` keeps "Winter opens in N days" from the opening moment until the next
  rebuild. SonarCloud's duplication failure is accepted: `web/` is a copy of `docs/`.
- **At go-live:** remove `X-Robots-Tag: noindex` from `web/_headers`.

## 2026-12-28: window countdown on an old page (branch fix/window-countdown)

- **Changed:** `countdown_js()` in `site/windows.py` now carries every remaining opening and
  deadline, so a page built in December reads "Winter window open" from 1 January, and
  "Window closed" after 1 February, without waiting for a rebuild.
- **Verified:** new test runs the script in node at 8 moments and compares it with the server
  render; it failed on the old code and passes now. `pytest -q` 365 passed, 4 skipped. Both
  built pages checked in Chrome with the clock moved to 30 Dec, 1 Jan and 2 Feb.
- **Not included:** rebuilt pages. The next daily update writes them; a local build is demo data.
- PR #9 (Cloudflare step 1) was squash-merged as b448092.

## 2026-12-28: data file for the new design (branch feat/design-a-data)

- **Changed:** `site/build_data.py` writes `web/data.js` (live rumours, finished moves, reporter
  records, news) in the daily update. No page reads it yet. The feed's filters moved into
  `build_feed.load_live` so both use the same list. Lauren Davidson (deal 512) is excluded.
- **Verified:** `pytest -q` 402 passed, 4 skipped. Every guard was removed in turn and caught. The
  current feed built from the same store before and after is identical. The data file was built
  from 999 real reports in the ledger: 15 live players, 100 finished moves.
- **Not proven:** the run on GitHub, whose store also holds posts that made no rumour.
- **/code-review:** 5 important findings and 1 nit, all fixed with a test each: news of a player
  staying raised his chance of leaving; old rumours stayed when the market went quiet; calls got
  credit when the announcement day was unknown; a player appeared twice across a window change;
  a deal agreed elsewhere left the old club at 80%; the leaked-key check skipped brand-new files.
- **Independent review (fresh tab, 0fb3109):** 5 important and 4 minor findings, all fixed; the new
  tests failed 12 times on the old code. A report naming no club could override a club's denial;
  a collapsed agreement removed rival clubs; reporters got credit for clubs they never named;
  agreement days and future dates were shown as signing days; women's signings, last season's
  dates and "BST" times could slip in. The ledger has no per-report club, so a call now counts
  only if its headline names the club. `scoring/score.py` has the same weakness (not changed).
- **Re-check of that fix (same tab, 2030501):** all 9 fixed, nothing important new. Left as rare:
  short nicknames ("Madrid", "Inter") can match a second club, and the list of women's names has gaps.

## 2026-12-28: the new design's pages (branch feat/design-a-pages)

- **Changed:** `web/` now holds design A as hand-written pages that draw `web/data.js`: 43 credited
  photos, live stories made from the reports, two hand-written stories for finished deals, no bookmaker
  odds. The daily update no longer copies the old pages into `web/`; `docs/` (GitHub Pages) is untouched.
  Old `feed.html` links lead to the rumours. Scripts may only come from our own files. DESIGN.md rewritten.
- **Data file:** the three CodeRabbit fixes from PR #11, one spelling for Brighton and Monaco, and two
  new fields: the club each report is about, and the window dates.
- **Verified:** `pytest -q`, and `checks/site.py` in the prototypes folder: every page in Chrome with the
  real headers at 8 screen sizes, with ledger, published, hostile and empty data. Each escape and guard
  was removed in turn; the ones left uncaught hold no outside text.
- **/code-review, twice:** 9 then 6 important findings, all fixed, each with a check that fails without
  the fix. Main ones: no warning when updates stop; doubted rumours shown as normal; saved calls and
  clubs lost; Back losing your place; a new contract shown as a move; the name tile covering the headline.
- **/security-review:** nothing found (run on 7037322, before the fixes below).
- **Independent review (fresh tab, 7037322):** 6 findings, 5 fixed with tests that fail on that commit:
  reports we did not count shown with a percentage; a move just ruled out still called "Possible"; late
  "updates have stopped" warning on older data; ended calls vanishing; blank page if a data file is missing.
  The sixth is merge timing: the daily run on main can make `web/feed.html` conflict; keep this branch's.
- **Re-check of those fixes (same tab, 4e95e77):** one important gap, now fixed with tests that fail on that
  commit: a player with a live rumour was filed as "Ruled out" when a different club was ruled out. Also
  "ruled out" now appears wherever such a number is shown, and old calls say what became of the player.
- **Not proven:** Cloudflare's own handling of `_headers` and `feed.html`, and the run on GitHub.

- **Merged:** PR #12, squashed as 617675e, 2026-12-29. Cloudflare built it; the site still has no address there.

## 2026-12-29: small fixes before go-live (branch fix/go-live-follow-ups)

- **Data file:** a report calling his club "Ligue 1 club AS Monaco" no longer reads as a move; a club linked
  and ruled out on one day counts as still open everywhere; club spellings from the last file keep
  working; finished moves carry the last day a report belongs to their window; the file is swapped in whole.
- **Pages:** calls remember the day of the report they were made on, so an earlier window's move is not
  given as the answer; every page warns when the browser will not save; ruled-out players lead only
  when nobody else can; the quiz's best score keeps its real length; source links are 44px; a headline
  full of spaces no longer slows the page.
- **Not a bug:** Inter Miami counted for Inter Milan only in a made-up club list. The ledger names Inter Miami,
  so the real data gets it right.
- **Verified:** `pytest -q`; each fix undone in turn makes its test fail; `checks/site.py`, 12 browser runs.
- **/code-review:** 2 findings, both fixed with tests that fail without the fix: one refused save stopped a tab
  from seeing calls made in another; a short perfect quiz replaced a longer perfect one.
- **/security-review** on 7fe7d67: nothing found. Browser check re-run on 7fe7d67: 12 runs, 0 failed (after limiting it to four
  browsers at once; with six it timed out opening pages).

- **Merged:** PR #13, squashed as c2c9e41, 2026-12-29.

## 2026-12-29: test address for the new design (branch feat/test-address)

- **Changed:** `workers_dev` is true, so Cloudflare gives the new design a test address when this merges. GitHub
  Pages, the public site, is untouched.
- **Decision (Harshil):** no Access login. Cloudflare wants a payment card even for the free plan, and
  the code and data are already public. The address is not linked anywhere and carries `noindex`.
- **Verified:** `pytest -q`. The address itself can only be checked after the merge.

- **Merged:** PR #14, squashed as ce23cde, 2026-12-29, on Harshil's word for that PR only.
- **Checked on Cloudflare:** all 93 files match GitHub with the 6 security headers; old `feed.html` links work; files outside
  `web/` give 404; every page in Chrome at 4 screen sizes, 0 failed. The first run, about a minute after the
  address appeared, got some 404s; the full re-run and 200 repeat requests got none.

## 2026-12-29: the real address (branch feat/real-address)

- **Changed:** Cloudflare serves the new design at `transfer-truth.har27il.com`; the workers.dev address is off.
- **Decision (Harshil):** connect it before the three green daily updates, because there is no audience yet. `noindex`
  stays, and GitHub Pages stays up, until those updates are green.
- **Verified:** `pytest -q`. The address itself can only be checked after the merge.

- **Merged:** PR #15, squashed as 3571c47, 2026-12-29, on Harshil's word for that PR only.
- **Checked on the real address:** valid certificate, http goes to https, the 6 security headers, old `feed.html` links,
  files outside `web/` give 404, every page in Chrome at 4 screen sizes; the portfolio still loads.

## 2026-12-30: open the site to search engines (branch feat/open-to-search)

- **Changed:** `X-Robots-Tag: noindex` is gone from `web/_headers`. GitHub Pages is untouched.
- **Why now (Harshil):** the four scheduled updates of 29 Dec (52418503482, 52547060369, 52589580033, 52625327892) were green,
  left the pages alone, wrote every new field, and the live `data.js` equals the one on main. All four came on one day;
  in 52589580033 the AI service timed out on 3 headlines (released for retry) and 8 of 13 outcome lookups.
- **Checked:** Cloudflare's own `robots.txt` on the address is comments only and blocks nobody.
- **Known limit:** pages sit behind `#/` links, so search engines see one page, not one per player.
- **Verified:** `pytest -q`; `checks/site.py`. The live header can only be checked after the merge.
- **To undo:** put the header line back; search engines may take a while to drop the site.

- **Merged:** PR #16, squashed as e730000, 2026-12-30, on Harshil's word for that PR only.
- **Checked on the real address:** no `noindex`, the 5 other security headers on every path tried, all 93 files match
  GitHub, 65 pages in Chrome at 2 sizes, files outside `web/` give 404; the portfolio still loads.

## 2026-12-30: forward the old GitHub address (branch feat/forward-old-address)

- **Changed:** `docs/CNAME` names `transfer-truth.har27il.com`, so GitHub Pages should send every old link there.
- **Why this way:** a permanent forward (301), page for page, with no change to the daily update, which only rewrites
  `docs/index.html` and `docs/feed.html`. The old pages are still built, but nobody should see them.
- **No test on purpose:** the suite gates the daily update, and removing the domain in GitHub's settings deletes this
  file; a test would then stop the updates.
- **Verified:** `pytest -q`; the rebuild and commit steps run in a throwaway copy leave the file alone. The forward itself
  can only be checked after the merge.
- **To undo:** revert the commit. Browsers may remember the forward for a while.

- **Merged:** PR #17, squashed as fff9688, 2026-12-30, on Harshil's word for that PR only.
- **Checked live:** the old home page, `index.html` and `feed.html` answer 301 and end on the new site; the portfolio loads.
  Not yet shown: that the forward survives a real scheduled update.

## 2026-12-30: show when the site was last updated (branch feat/show-update-time: 05667c5, 7120c4f and the next commit)

- **Changed:** the foot of every page, the home page and the rumours page say "Updated N hours ago" with the exact time
  on the reader's own clock. Phones show it on the home page too (it was hidden there).
- **Late warning:** in a window it now comes after 30 hours, not 48 ("running late", then "stopped" from 48). Why 30: of
  218 gaps between scheduled updates in summer 2026, two healthy ones reached 24.4 hours and the three outages 38 to 80. Outside
  one it stays at 120, because updates are then twice a week. The frozen old feed keeps its own limits.
- **Tabs left open:** the age is worked out again on every page and when the tab is opened again. Reloading the page instead
  was tried in 7120c4f and dropped: it could lose unsaved calls, a quiz or filters. New rumours still need a reload.
- **Trap avoided:** browsers and Node versions word a joined date and time differently, and the tests gate the daily
  update, so the page joins the two itself and the test accepts any time zone name.
- **Verified:** `pytest -q`; each new line removed in a copy makes a new test fail; Chrome, 9 pages at 5 widths, on time and late.
- **To undo:** revert the commit.
