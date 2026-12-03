# Deployment

## Current state vs target

| | Now | Target (not done) |
|---|---|---|
| Host | GitHub Pages | Cloudflare static assets |
| Deploy trigger | `.github/workflows/static.yml`: push to `main` (or manual run) runs the checker, stages an allow-list into `_site/` with `scripts/stage_site.sh`, checks it, and uploads only `_site/` | to be defined at the move |
| Custom domain | `CNAME` contains `goaiarchitect.com` | same domain, DNS pointed at Cloudflare |
| Response headers | Not configurable on GitHub Pages | `cloudflare/_headers` (ready, inactive) |
| Embedded demo | `demo/gmi-savings-tracker.html` on this site; live tracker at `https://evo3-ecosystem.github.io/gmi-savings-tracker-v3/` | unchanged |

`cloudflare/_headers` is ignored by GitHub Pages. Its syntax was written from memory because the Cloudflare docs could not be fetched when it was authored. Verify it with `wrangler dev` or a preview deploy and inspect real responses before go-live.

## Manual steps still owed by the owner

These need repository-admin or DNS access and cannot be done from code.

1. GitHub: Settings > Pages > set **Source: GitHub Actions** (today it is also set to deploy from the `main` branch, so every push deploys twice), and enable **Enforce HTTPS**.
2. DNS: confirm the records for `goaiarchitect.com` match what GitHub Pages requires today. When moving to Cloudflare, change them to the records Cloudflare gives for the new project, and lower the TTL beforehand.
3. The repository has a stale `gh-pages` branch (last updated 2026-11-14, README and an old `index.html`); it is not used by any deploy. Delete it once Pages is on "GitHub Actions". Keep the GitHub Pages deployment itself until a Cloudflare site is verified on the real domain.
4. Account Settings > Pages > Verified domains: verify `goaiarchitect.com` (and `goaiarchitect.io`) so no other account can claim them.
5. Before go-live on Cloudflare: test `cloudflare/_headers` in a preview deploy (see CSP TODOs in the file).
6. Watch the repository for issues titled "Scheduled link check failed" and "Site down (uptime check)", which the workflows open and update.

## Checks that run in CI

| Workflow | Trigger | What it does |
|---|---|---|
| `link-check.yml` | pull request, push to `main`, weekly Monday 06:17 UTC, manual | Runs `python3 scripts/check_site.py`, then lychee over `**/*.html`, `README.md` and `docs/*.md` (retries, cache, accepts 200-299 and 429; skips `projects/` and a few hosts that block bots or are fonts/namespaces). On a scheduled failure, opens or comments on one issue. Uses `lycheeverse/lychee-action@v2.9.0`, a tag confirmed to exist via `git ls-remote`. |
| `uptime.yml` | scheduled for every 30 minutes (minutes 7 and 37), manual; GitHub throttles schedules, so real runs were every 4 to 8 hours in Nov 2026 | `curl -fsS --retry 3` on the three live URLs; fails if the tracker response carries `X-Frame-Options` or a CSP `frame-ancestors`. Opens or comments on one issue on failure; closes it on recovery. |
| `static.yml` | push to `main`, manual | Checker gate, then `scripts/stage_site.sh` and a second check on `_site/`, then deploys only `_site/`. |

`scripts/check_site.py` rules (offline, stdlib only; `--selftest` exercises each rule):
`LOCAL_REF`, `IFRAME_TITLE`, `FORBIDDEN` (`goaiarchitect.io`, `localhost`, `127.0.0.1`, `side-hustle`, bare calendly links, `snapaiarchitect.github.io`; `projects/` excluded, plus on every page: the old `gosidehustlesisi` account, gmail addresses and private-repository links), `EMPTY_HREF`, `CDN_VERSION`, `CANONICAL`, `SITEMAP`, `ROBOTS`.

## Rollback plan

- Content regression on GitHub Pages: revert the offending commit on `main` (`git revert <sha>`) and push; `static.yml` redeploys. Or re-run an earlier successful deploy run from the Actions tab.
- After a move to Cloudflare: repoint DNS back to GitHub Pages (kept intact, see step 3) and wait for the lowered TTL.
- A bad headers change: remove or revert `_headers` and redeploy; the site works without it.

## "Last verified" policy

Any page that states a fact with a date ("last verified", "as of") must be re-checked at least every 90 days or the date removed. When verifying, update the date in the same commit. The weekly link check and the 30-minute uptime check are the automated signals; neither verifies content accuracy. The 90-day interval is a proposed policy for the owner to confirm or change.

## Known issues file
`scripts/check_site_known.txt` lists failures the checker does not count (currently 5 missing images on one archived, unlinked page). Each entry must still match a real failure; a stale entry fails the check, so the list cannot turn into a blanket skip.

## Required check and deploy gate
`site-check` (offline, deterministic) runs on every pull request and as a step before each Pages deploy in `static.yml`, so a failing check blocks the deploy. External link checking (`links`) is advisory on pull requests and fails only on main and the weekly run. Owner step: Settings > Rules > Rulesets > Require status checks > add `site-check`.
