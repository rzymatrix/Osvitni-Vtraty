---
status: Draft
owner: "Idea owner — teacher (МАН research supervisor), with their student"
updated_at: "2026-12-09"
depth: "medium"
---

# Idea brief — osvitni-vtraty

## 1. Raw idea

> Привіт, я з моїм студентом пишу МАН роботу. Ми хочемо побудувати веб сайт для аналізу освітніх втрат в Україні через тривоги. Він має працювати таким чином: в мене є API від alerts in ua через який можна отримати інформацію про тривоги в україні та їх рівень. має бути база даних, в якій буде зберігатися історія тривог. Користувач буде заходити на сайт, вибирати регіон, в якому знаходиться його школа, додавати таблицю з його складом та після його отримувати інформацію про освітні втрати: які предмети коли вилетіли через тривогу, які предмети найчастіше випадають через тривогу тощо. Сам вебсайт має виглядати стильно та мінімалістично, щоб все було зрозуміло та легко зробити. Я планую хостити її на github pages.

## 2. Problem

Air-raid alerts interrupt school lessons in Ukraine, but a school has no easy way to see how much
teaching time it lost, and in which subjects. Owner wants, for a given school (owner-reported):

- which lessons, and when, were cut by an alert;
- which subjects lose time most often, plus similar summaries.

**Loss rule (owner decision, 2026-12-09):** loss is counted in **minutes of overlap** between a
scheduled lesson and an alert covering the school's area. Partial losses count as partial.
Note: this measures scheduled time that overlapped an alert. It is not verified actual lost
teaching, because lessons may continue in shelters or online (assumption, see §6).

Observable outcome: a user picks the school's area, adds the school timetable, and sees per-lesson
and per-subject lost minutes for the analysed period, starting September 2026 (owner-reported).
The analysis also serves as the basis of the owner's and student's МАН research paper.

## 3. Users

- **Any school in Ukraine** (owner decision, 2026-12-09): teachers, school administration,
  students, parents who upload their own school's timetable. Needs: simple, clean, minimal UI
  ("стильно та мінімалістично, щоб все було зрозуміло та легко зробити", owner).
- **Owner and student** (МАН researchers): use the same analysis for the research paper.
- **Operator:** owner (assumed), who runs the rented server and the alert data collection and
  holds the alerts.in.ua token. Who maintains it after МАН is not established.

## 4. Why now

Owner-reported deadlines (2026-12-09):
- **local test version by 2026-12-11** ("тестову версію локально до післязавтра");
- **live public site before January 2027** ("живий сайт до січня").

Driven by the МАН research schedule. Also, alerts.in.ua keeps only about one month of history,
so data collection that starts later loses more of the school year to the archive-only path.

## 5. Out of scope

Confirmed constraints (owner):
- Alert data: **alerts.in.ua API where it can supply data; everything else from the public archive**
  (Vadimkin/ukrainian-air-raid-sirens-dataset), decided 2026-12-09.
- Analysis period starts **September 2026** (start of school year).
- School location chosen down to **raion level** (oblast → raion), decided 2026-12-09.
  Hromada-only alerts are therefore not attributed to a specific school.
- Hosting on a **rented server** (replaces the original GitHub Pages plan, because Pages cannot keep
  the token secret or run a database/collector).
- The API token is never shipped to the browser (alerts.in.ua rule).

Not in scope (inferred from the raw idea, not explicitly discussed; to confirm in specify):
- school accounts, logins, or comparing schools against each other;
- verifying whether lessons actually stopped (shelter/online teaching);
- alerts before September 2026.

## 6. Risks

1. **Archive coverage for September–November 2026 (weakest assumption).** The archive README
   mentions known gaps around its September 2026 source switch. That is the start of the period
   being analysed. The CSV rows have not been inspected. Gaps would understate losses at the start
   of the year. Reversible: it is a data check, not a design commitment.
2. **Two sources stitched together.** The archive comes from ukrainealarm/eTryvoga and the live data
   from alerts.in.ua. Start/end times and area boundaries may differ, so totals may shift where
   the two sources meet. The paper should state the method and the date where the sources switch.
3. **Overlap minutes ≠ actual lost teaching.** Lessons may continue in shelters or online, so the
   figure is an upper-bound estimate of scheduled time hit by alerts (assumption). This matters
   for how the МАН paper phrases its conclusions.
4. **Raion granularity.** Owner chose raion level. Alerts declared only for a hromada will either
   be dropped or wrongly attributed to the whole raion, and how real API/archive records look at
   raion level has not been observed.
5. **Deadline.** The local test version is due in about 2 days (2026-12-11). This drove the two-step
   plan in §7.
6. **Operations.** The rented server, the token and daily collection need an owner and a budget
   after МАН. Not established (reversible).

The original GitHub Pages plan was superseded: Pages serves static files only, while the API token
must stay server-side and API history covers only about one month.

| Claim / question | Class | Source / origin | Finding / limit |
|---|---|---|---|
| Owner has an alerts.in.ua API token | owner-reported | owner, 2026-12-09 | — |
| API token must not be exposed in client-side web code | source-verified | https://devs.alerts.in.ua/ (read 2026-12-09) | "Не харкодьте токен в коді, що отримує користувач (…веб-сторінка)"; public services should proxy via own server |
| History depth via API | source-verified | https://devs.alerts.in.ua/ (read 2026-12-09) | Only `/v1/regions/{uid}/alerts/month_ago.json` documented (≈1 month back); separate limit 2 req/min; general limit 8–12 req/min per IP |
| Alerts carry a level | source-verified | https://devs.alerts.in.ua/ (read 2026-12-09) | `alert_level` red/yellow; `alert_type` (air_raid, artillery_shelling, …) and per-threat types |
| Storing / redistributing API data is permitted | unknown | docs page links to "Правила", not read | Docs allow caching (If-Modified-Since); storage/redistribution rules not checked |
| Owner plans hosting on GitHub Pages | owner-reported | owner, 2026-12-09 | Pages hosts static content only (general platform knowledge, not re-verified this session). **Superseded:** owner decided to rent a server ("тоді ми візьмемо сервер в оренду", 2026-12-09) |
| "таблиця з його складом" means the school timetable (розклад) | assumption | interviewer reading of raw words | Stated in a question on 2026-12-09; owner did not correct it, but never explicitly confirmed it |
| Needed history starts September 2026 (start of school year) | owner-reported | owner, 2026-12-09 | API month window alone cannot supply it from a December 2026 start |
| Public archive covering 2026 exists | source-verified (README/commits only) | https://github.com/Vadimkin/ukrainian-air-raid-sirens-dataset (read 2026-12-09) | MIT license, attribution link requested; daily bot commits through 2026-12-09; official data via ukrainealarm API (+eTryvoga for levels) since Sept 2026, Telegram before; levels oblast/raion/hromada; README mentions **known gaps around the Sept 2026 source switch** (not read in detail); CSV rows not opened, so Sept–Dec 2026 coverage not confirmed |
| alerts.in.ua supports sub-oblast alerts | source-verified (docs only) | https://devs.alerts.in.ua/ (read 2026-12-09) | `location_type` enum: oblast, raion, city, hromada, unknown; Alert has `location_oblast`, `location_raion`; history `uid` = "області, району або громади"; full uid list in a linked Google Sheet (not opened). Docs show only an oblast example: real raion/hromada records not observed |
| Archive and alerts.in.ua describe the same alerts | unknown | — | Different upstream sources; boundaries/times may differ |

Critique so far: inline only (no independent critic dispatched).

## 7. Recommendation

**Owner-accepted (2026-12-09): build in two steps.**

- **Step 1, local test version by 2026-12-11:** runs locally on archive data. The user picks oblast
  → raion, uploads the school timetable, and sees lost minutes per lesson and per subject from
  September 2026, including the most-affected subjects.
- **Step 2, public site before January 2027:** a rented server with a database of alert history.
  It collects alerts daily from alerts.in.ua (token kept server-side) and fills Sept–Nov 2026 and
  any gaps from the archive. The site is public, minimal and clean.

Decisions accepted by the owner: rented server instead of GitHub Pages; loss = minutes of overlap;
period from September 2026; raion granularity; sources = alerts.in.ua where available, otherwise
the archive; audience = any school in Ukraine.

Rejected alternatives:
- Pure GitHub Pages with the token in the page: forbidden by the alerts.in.ua rules.
- Doing the full server version for the 2-day test: too risky for the deadline.
- Collecting only from launch: does not cover September 2026.

Main trade-off: data consistency (two sources) traded for full coverage of the school year.

**Outcome: ready-for-specify.** Specify step 1 first; step 2 can reuse this brief.
Before relying on results, open the archive CSV for Sept–Nov 2026 (§8).

## 8. Open questions

| Question | Consequence | Blocking? | Verification action | Owner |
|---|---|---|---|---|
| Does the archive have complete raion-level data for Sept–Nov 2026 (the "known gaps")? | Understated losses at start of year | Nonblocking for specify; blocking for paper conclusions | Open `official_data_*.csv`, count rows per day/raion for Sept–Nov 2026, read README gaps note | Owner + student |
| Does the alerts.in.ua API actually return raion-level alerts? | Step 2 data may be oblast-only | Nonblocking (step 2) | Call `/v1/regions/{raion uid}/alerts/month_ago.json` with the token | Owner |
| Do alerts.in.ua and the archive agree on the overlapping month? | Inconsistent totals at the switch-over date | Nonblocking | Compare one month of both for a few raions | Student |
| "таблиця з його складом" = timetable (розклад)? | Input design | Nonblocking (assumed, not contradicted) | Confirm at the start of specify | Owner |
| Timetable input: format (file upload vs form), bell times, shifts, weekly variations, holidays/school calendar | Determines the input step and loss accuracy | Nonblocking — decide in specify | Specify interview | Owner |
| Are uploaded timetables stored on the server (public tool), and for how long? | Privacy/data handling for step 2 | Nonblocking — decide in specify | Specify interview | Owner |
| Who pays for and maintains the server after МАН? | Site may go offline | Nonblocking | Owner decision | Owner |
| Does alerts.in.ua "Правила" allow storing and republishing derived data? | Legal/ethical use of API data | Nonblocking for step 1; check before step 2 goes public | Read the rules linked from devs.alerts.in.ua | Owner |
