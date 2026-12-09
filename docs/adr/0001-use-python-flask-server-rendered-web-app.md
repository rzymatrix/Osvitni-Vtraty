---
status: Accepted
owner: "Idea owner (МАН research supervisor)"
reviewers: []
updated_at: "2026-12-09"
feature_size: "n/a (foundation)"
ticket: ""
---

# 0001 — Build the site as one Python + Flask server-rendered web app

- **Status:** Accepted
- **Date:** 2026-12-09
- **Deciders:** idea owner (with their student), survey foundation session

## Context

osvitni-vtraty must store alert history, keep the alerts.in.ua token secret, import an archive and
collect alerts daily, and serve a simple public site where a school uploads a timetable and sees lost
lesson minutes. GitHub Pages was ruled out in the idea brief because it cannot hold a secret or run a
database/collector. A local test version is due 2026-12-11 and a public site before 2027-01.

## Decision drivers

- Student knows Python; the analysis (CSV import, interval overlap) is natural in Python (owner, 2026-12-09).
- Token must stay server-side (alerts.in.ua rule, idea-brief §5).
- Two-day deadline for the local version: minimum tooling, no frontend build step.
- Same code must run locally (step 1) and on a rented server (step 2).

## Considered options

1. **Python + Flask, server-rendered Jinja2 pages, CLI commands for data jobs** — one process type, one language.
2. **Python API (FastAPI) + separate JS single-page frontend** — cleaner API split, but two codebases and a JS build.
3. **Node.js full stack** — one language front and back, but the student does not know JavaScript.

## Decision outcome

**Chosen:** Option 1. The owner proposed Flask; it fits the student's skills, needs only Python
installed, keeps the token on the server, and lets data jobs (`flask import-archive`,
`flask collect-alerts`) share the same code and config as the site.

## Consequences

**Positive**
- One language and one repo; the student can read and explain all of it in the МАН paper.
- No npm/build; static assets are vendored files.
- Flask CLI gives import/collector commands for free, schedulable by cron in step 2.

**Negative**
- Server-rendered pages are less interactive than a SPA; charts need small JSON endpoints + Chart.js.
- Flask is synchronous; slow upstream calls belong in CLI jobs, never in request handlers.

**Neutral**
- A JSON API for other clients can be added later as extra blueprints without changing the core.

## Links

- Idea brief: [[../idea-brief.md]] §5, §7
- Architecture map: [[../architecture-map.md]] §Stack, §C4
- Related ADR: [[0002-store-alert-history-in-sqlite-with-plain-sql]], [[0003-organize-code-as-domain-modules-with-pure-loss-core]]
