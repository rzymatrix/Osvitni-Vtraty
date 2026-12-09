---
status: living
updated_at: "2026-12-09"
---

# Roadmap — osvitni-vtraty

> **A decomposition, not a promise.** The overall idea broken into incremental steps: what each
> step is, where it comes from, how big it is — or that nobody has looked at it yet — and in which
> order, and parallel lanes, we walk them. **No dates** (except shipped history), **no scores** —
> order is the prioritization. The *solution* for any step lives in its `docs/features/<slug>/`
> spec, not here.

## Destination

Any school in Ukraine can pick its oblast and raion on a public, minimal site, upload its timetable, and see how many scheduled lesson minutes per lesson and per subject overlapped air-raid alerts since the start of the September 2026 school year, from alert history the site keeps current daily.

## Steps

| # | Step | Source | Size | Status |
|---|---|---|:---:|---|
| 1 | **Scaffold** — the Flask + SQLite skeleton boots, tests and migrations run (`_scaffold`) | `docs/architecture-map.md` §Module inventory; `docs/features/_scaffold/tasks.json` | S | idea |
| 2 | **Archive alerts in the local DB** — oblast → raion catalogue + `flask import-archive` loads the public archive CSV into SQLite, each alert tagged with its source | `docs/idea-brief.md` §7 Recommendation (step 1), §5 Out of scope (sources, raion level) | M | idea |
| 3 | **Timetable upload** — a user uploads the school timetable and sees the parsed lessons (subject, weekday, start, end) | `docs/idea-brief.md` §2 Problem, §1 Raw idea | S | idea |
| 4 | **Loss report** — pick oblast → raion + upload timetable → lost minutes per lesson and per subject, most-affected subjects chart (local test version = steps 1–4) | `docs/idea-brief.md` §2 Problem (loss rule), §7 Recommendation (step 1) | M | idea |
| 5 | **Daily alerts.in.ua collector** — `flask collect-alerts` pulls alerts server-side with the token, throttled, resumable, deduplicated against archive rows | `docs/idea-brief.md` §7 Recommendation (step 2), §5 Out of scope (token rule) | M | idea |
| 6 | **Sept–Oct 2026 backfill** → see [Not yet specified](#not-yet-specified) | `docs/idea-brief.md` §6 Risks (risk 1), §7 Recommendation (step 2: "fills Sept–Nov 2026 and any gaps") | fog | idea |
| 7 | **Public site on the rented server** — the app served publicly (gunicorn + reverse proxy + HTTPS), collector on cron | `docs/idea-brief.md` §7 Recommendation (step 2), §5 Out of scope (rented server) | S | idea |

## Not yet specified

| Area | What we'd have to learn | Blocks | How it gets sharpened |
|---|---|:---:|---|
| Alert history for 8 Sep – 31 Oct 2026 | The archive has zero rows for 8 Sep – 31 Oct 2026 (and none for October at all); its README lists this as a TODO backfill from ukrainealarm / eTryvoga ([datasets/README.md "Known gaps"](https://github.com/Vadimkin/ukrainian-air-raid-sirens-dataset/blob/main/datasets/README.md)). alerts.in.ua keeps ~1 month. Unknown: which source can still supply raion-level history for that window, in what format, under what terms — or whether the archive gets backfilled upstream first | 6 | Recon pass: check ukrainealarm API history access + eTryvoga, re-check the archive for an upstream backfill |

## Out of scope

- School accounts, logins, comparing schools against each other — not in the brief; inferred, to confirm in specify (`docs/idea-brief.md` §5).
- Verifying whether lessons actually stopped (shelter / online teaching) — the metric is overlap minutes, an upper-bound estimate (`docs/idea-brief.md` §6 risk 3).
- Alerts before the September 2026 school year — the analysis period starts there.
- Attributing hromada-only alerts to a school — location is chosen to raion level.

## Open decisions

| # | Question | Type | Owner | Blocks |
|---|---|:---:|:---:|:---:|
| D1 | Timetable input: file upload vs form, file format, bell times, shifts, weekly variations, holidays / school calendar? (and: "таблиця з його складом" = розклад?) | grilling | human | 3 |
| D2 | Does `/v1/regions/{raion uid}/alerts/month_ago.json` actually return raion-level alerts? Needs one call with the owner's token | task | human | 5 |
| D3 | Do alerts.in.ua rules allow storing API data and publishing derived statistics? The docs say "Правила" apply but the rules are not linked or findable; ask alerts.in.ua directly | task | human | 7 |
| D4 | Does the public site store uploaded timetables, and for how long? | grilling | human | 7 |
| D5 | Who pays for and maintains the server after МАН? | grilling | human | — |
| D6 | Do the archive and alerts.in.ua agree (start/end times, area boundaries) over their overlapping month? | research | agent | 5 |

## Decisions so far

- Loss = minutes of overlap between a scheduled lesson and an alert covering the school's raion → [`docs/idea-brief.md` §2](./idea-brief.md)
- Two steps: local test version on archive data first, then the public server version → [`docs/idea-brief.md` §7](./idea-brief.md)
- Rented server instead of GitHub Pages; token server-side only → [`docs/idea-brief.md` §5](./idea-brief.md), [ADR-0001](./adr/0001-use-python-flask-server-rendered-web-app.md)
- Alert history in SQLite with plain SQL → [ADR-0002](./adr/0002-store-alert-history-in-sqlite-with-plain-sql.md)
- Domain modules with a pure loss core → [ADR-0003](./adr/0003-organize-code-as-domain-modules-with-pure-loss-core.md)
- Sept–Oct gap kept in scope as fog (not dropped, not merely labelled) → this roadmap, `## Not yet specified`

## Dependency graph

```mermaid
flowchart LR
  s1["1 · Scaffold"] -->|package layout, DB, migration runner| s2["2 · Archive alerts"]
  s1 -->|web blueprint, base.html| s3["3 · Timetable upload"]
  s2 -->|alerts table + raion catalogue for the picker| s4["4 · Loss report"]
  s3 -->|parsed lessons are the overlap input| s4
  s2 -->|alerts schema, source column, dedup key| s5["5 · Collector"]
  s2 -->|writes into the same alerts table| s6["6 · Sept–Oct backfill (fog)"]
  s4 -->|the page the public site serves| s7["7 · Public site"]
  s5 -->|cron job the server runs| s7
```

## Execution path

Zones are the target paths from `docs/architecture-map.md`; none exist yet (scaffold not materialized), so all are `(new)`.

| Wave | Steps | Zone per step (why parallel-safe) | Unlocks |
|:---:|---|---|---|
| 1 | 1 | whole repo skeleton (new) | 2, 3 |
| 2 | 2 ∥ 3 | 2: `osvitni/regions/`, `osvitni/alerts/`, `migrations/` (new) · 3: `osvitni/timetable/`, upload page in `osvitni/web/` (new) — disjoint modules, step 2 has no web route | 4, 5, 6 |
| 3 | 4 ∥ 5 | 4: `osvitni/losses/`, report pages in `osvitni/web/` (new) · 5: `osvitni/alerts/sources/alerts_in_ua.py`, `osvitni/alerts/cli.py` (new) — losses only reads alerts via the repo | 7 |
| 4 | 7 | `deploy/` (new) — server config, cron | — |

Step 6 (fog) enters no wave until its recon pass gives it a size.

## Shipped

| Step | Shipped | Link |
|---|---|---|
