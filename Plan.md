# MBA CET Mock Test Tracker — Project Plan

**Version:** 1.2 (planning baseline, approved amendments and implementation records).
**Target examination:** MAH MBA/MMS CET 2027.
**Plan date:** 20 December 2026.
**Last updated:** 2 January 2027.
**Application version:** 0.1.0.
**Database schema version:** 2.
**Project status:** Stages 1–9 have completed functional implementation and acceptance. Stage 9 documentation, Graphify regeneration and the final Git checkpoint are pending. Stage 10 — Windows launcher and packaging is next.
**Automated regression baseline:** 763 passing tests.

> This document is the source of truth for building V1.
> Follow the confirmed scope, formulas, validation rules,
> page contracts and acceptance criteria.
> Section 17 takes precedence over the original goal-related
> requirements. The approved Stage 8 scope revision and
> subsequent implementation records take precedence over
> superseded planning requirements.
> The original research snapshot remains unchanged.
> Its external sources have not been independently reverified.
> Do not introduce additional features or change approved
> decisions without developer approval.

## Contents

1. [Project objectives and scope](#1-project-objectives-and-scope)
2. [Confirmed decisions](#2-confirmed-decisions)
3. [Exam pattern and research knowledge base](#3-exam-pattern-and-research-knowledge-base)
4. [Technology and architecture](#4-technology-and-architecture)
5. [Project directory](#5-project-directory)
6. [Database and data rules](#6-database-and-data-rules)
7. [Mathematical analysis engine](#7-mathematical-analysis-engine)
8. [Recommendation engine](#8-recommendation-engine)
9. [User interface design](#9-user-interface-design)
10. [Pages, routes, and workflows](#10-pages-routes-and-workflows)
11. [Application lifecycle and offline operation](#11-application-lifecycle-and-offline-operation)
12. [Backup, restore, and privacy](#12-backup-restore-and-privacy)
13. [Windows packaging](#13-windows-packaging)
14. [Development roadmap](#14-development-roadmap)
15. [Testing and acceptance](#15-testing-and-acceptance)
16. [Risks, deferred features, and review gates](#16-risks-deferred-features-and-review-gates)
17. [Approved amendment — Difficulty-specific goal profiles](#17-approved-amendment--difficulty-specific-goal-profiles)
18. [Implementation progress and acceptance](#18-implementation-progress-and-acceptance)

---

## 1. Project objectives and scope

Build a lightweight, personal **offline MBA CET mock result tracker**. The user takes mock tests on external platforms, enters their results manually, sets their own section targets, and monitors preparation progress across providers and difficulty levels.

### 1.1 What the application must answer

- What is my current combined performance out of 150?
- Am I improving compared with previous mocks?
- How much more do I need to score to reach my current overall and section targets?
- Which sections have the largest observed deficits?
- How consistent are my marks?
- Is a change in the mix of mock difficulties affecting my observed performance trend?
- How do my results vary across mock providers?

### 1.2 Included in V1

- Manual mock result entry, editing, deletion, and history.
- User-defined institutes and autocomplete from existing providers.
- Personal section targets, automatic overall target, and saved target versions.
- Combined dashboard with score trends, moving average, gaps, priorities, and insights.
- Filterable Overall Analytics containing descriptive statistics,
  score trends, moving averages and difficulty-aware goal progress.
- Section performance, consistency, difficulty composition and
  improvement priorities through the combined Dashboard.
- Direct two-mock comparison, filters, and descriptive statistics.
- Locally bundled examination knowledge base and rule-based recommendations.
- Professional, responsive interface: light, dark, high-contrast light, and high-contrast dark.
- Local backup and restore.
- Standalone Windows installer and launcher, without a separate Python installation.
- Entire application operational with internet disconnected.

### 1.3 Explicitly excluded from V1

- Uploading, hosting, generating, attempting, or storing mock question papers.
- Courses, teaching platform, syllabus completion, question banks, or topic/mistake tracking.
- Multiple user accounts, student/admin roles, authentication screens, cloud hosting, remote access, or online sync.
- Arbitrary difficulty bonuses, fixed difficulty-specific section expectations, unsupported CET percentile forecasts, rank predictions, or readiness probabilities.
- AI APIs, LLMs, vector databases, RAG, background web research, and network-dependent assets.
- 200-mark mock entry, automatic conversion of older marks into the 2027 scale, or combining unlike examination formats.
- Custom dashboard builders, PDF reports, CSV import/export, and topic mastery inference (not requested; defer unless approved).

## 2. Confirmed decisions

| Area | Decision | Status |
|---|---|---|
| Product | Personal, single-user mock result tracker | Confirmed |
| Scope | Results only; research is internal, not a course or study tracker | Confirmed |
| Exam | 2027 150-mark format only | Confirmed |
| Goals | Four independent profiles: General, Easy, Medium and Hard; exact section targets; General fallback; immutable version history | Implemented and verified |
| Overall analysis | Include all institutes and difficulty levels by default | Confirmed |
| Section analysis | Combined raw section statistics and difficulty-aware evaluation against applicable goals | Implemented and verified |
| Difficulty | Original raw marks preserved; applicable personal goals, signed gaps and attainment; advanced matched analysis retained in the backend | Implemented and verified |
| Frontend | Professional layout; six main pages and approved prototypes | Confirmed |
| Themes | Light, dark, high-contrast light, high-contrast dark | Confirmed |
| Backend | Python, Flask, SQLite | Agreed plan |
| Packaging | Option B: standalone Windows application | Confirmed |
| Windows delivery | Standalone PyInstaller one-folder bundle and Inno Setup installer | Planned for Stage 10 |
| Backup | Manual, pre-restore, pre-migration and daily changed-data backups; retain seven automatic backups | Implemented and verified |
| Startup and shutdown | Waitress loopback server, explicit application shutdown and terminal shutdown; Windows launcher and single-instance management pending | Partially implemented |
| Analytics interface | Single consolidated Overall Analytics view with filters, statistics, charts and difficulty-aware goal progress | Implemented and verified |
| Restore protection | Read-only preview, explicit confirmation, stale-preview rejection, verified recovery backup and rollback | Implemented and verified |
| Local security | Loopback binding, Host and Origin validation, CSRF protection and serialized request handling | Implemented and verified |

Proposed technical choices are the planning defaults, subject to verification and review. They are not claims that implementation has already been tested.

### Working principles

Apply the requested Ponytail, Karpathy Guidelines, and Caveman principles: minimum complete solution, standard library first, small changes, explicit assumptions, clear code, reproducible tests, and concise communication. Do not overengineer. Before changing requirements, state the trade-off and obtain agreement. Keep this plan and research rules synchronized with intentional changes.

## 3. Exam pattern and research knowledge base

### 3.1 Exam configuration

The supplied research package, dated 20 December 2026, identifies this as the published 2027 structure. Cite the research source register for provenance. Recheck the final official brochure/corrigendum before declaring a release current.

| Section | Key | Questions | Maximum marks | Share of total |
|---|---|---:|---:|---:|
| Logical Reasoning | LR | 60 | 60 | 40.00% |
| Abstract Reasoning | AR | 10 | 10 | 6.67% |
| Quantitative Aptitude | QA | 40 | 40 | 26.67% |
| Verbal Ability & Reading Comprehension | VARC | 40 | 40 | 26.67% |
| Total | | 150 | 150 | 100% (before rounding) |

- Duration: 120 minutes; approximately 48 seconds per item on average, not a timing recommendation.
- +1 per correct answer; no negative marking; five-option English online MCQ according to the research.
- Default pattern ID: `pattern2027`.
- The research records a two-attempt announcement (first compulsory, second optional, higher percentile taken) and notes that the detailed 2027 percentile procedure and final schedule require verification. Do not use attempt rules or historical percentile data to score mock tests.
- Older official formats in research (200 marks, 150 minutes) are reference-only. Do not admit them into V1 entry or analysis.
- Keep the pattern ID in each mock and goal record. Load maxima once from the validated official 2027 record; do not scatter magic numbers through templates or calculation code. No pattern editor is needed in V1.

Official source identified by supplied research: [CET Cell syllabus, MBA page 2](https://cetcell.mahacet.org/wp-content/uploads/2026/11/Cet_2027_28.pdf#page=2). All other source references are in the supplied `References.md` and `sources.json`.

### 3.2 Preserve the 14-file research package

Input: `MAH_CET_2027(1).zip`. Preserve all 14 research files, with their original content and filenames. Use the nine JSON files at runtime; keep the other five as development/reference documents.

| File | Role |
|---|---|
| exam_pattern.json | Versioned official pattern and separate attempt records |
| syllabus.json | Official scope, study extensions, historical observations |
| historical_exam_analysis.json | Historical evidence; not an individual prediction |
| score_percentile_data.json | Disabled publisher estimates and unavailable 2027 mapping |
| institute_information.json | Provider descriptions and benchmark limitations |
| difficulty_benchmarks.json | Disabled/unavailable score bonuses; future evidence requirements |
| analysis_rules.json | Metric specification and proposed default windows |
| preparation_strategies.json | General section-level review routines |
| sources.json | Source IDs, URLs, dates, and evidential status |
| Research.md | Comprehensive report |
| Methodology.md | Primary mathematical analysis specification |
| References.md | Complete source list |
| Limitations.md | Open questions and boundaries |
| Historical.csv | 34 historical numerical rows; reference-only |

The initial archive was checked for readable JSON, unique record IDs (128 total including 33 source records), and resolvable JSON source IDs. This is a structural check, not independent factual verification.

### 3.3 Knowledge base integration

- Read UTF-8 local files on startup. Validate schema version 1, cutoff, record IDs, required keys, status, source references, and active examination pattern.
- Validate that each maximum is positive, section keys match LR/AR/QA/VARC, and their sum is 150.
- Treat null and unavailable as unknown; never substitute fabricated benchmarks.
- Use reviewed Python functions for formula IDs and rule definitions. Never execute formula strings from JSON with eval/exec.
- Default recent window is 5; matched blocks are 12 each, minimum per group 3, coverage 75%. These are project safeguards, not validated optimal CET thresholds.
- Keep score bonus and percentile prediction disabled. User cannot silently enable unsupported adjustments.
- Source URLs are audit references only. Never fetch them during operation.
- If the pattern/rules fail validation, stop affected operations with a clear error instead of silently defaulting to an incompatible format.
- Research should be replaced only via a reviewed release/update; preserve existing pattern IDs and original marks.
- There is no syllabus-tracking page. General knowledge-based recommendations may use the preparation strategies associated with an observed weak section.

## 4. Technology and architecture

### 4.1 Technology stack

| Layer | Technology | Responsibility |
|---|---|---|
| Backend | Python 3 (pin a supported version during implementation) | Core logic, local IO, statistics |
| Web framework | Flask and Jinja2 | Routing, forms, server-rendered pages |
| Runtime server | Waitress | Serve production WSGI app locally |
| Storage | Python sqlite3 + SQLite | Mock, institute, goal storage |
| Analysis | Python standard library statistics, math, decimal as needed | Tested deterministic metrics |
| Frontend | HTML5, CSS3, vanilla JavaScript | Responsive professional interface |
| Charts | Locally bundled Chart.js | Interactive charts |
| Knowledge | JSON, Markdown, CSV references | Research snapshot |
| Tests | unittest and temporary SQLite files, Flask test client | Repeatable tests |
| Packaging | PyInstaller + Inno Setup (proposed) | Windows standalone runtime and installer |

No React, Node build pipeline, Pandas, NumPy, SQLAlchemy, Docker, PostgreSQL, external APIs, or paid hosting. Add further dependencies only if necessary for a confirmed behavior (e.g., a tray implementation).

### 4.2 Architecture and data flow

```mermaid
flowchart TD
    U[Local user] --> B[Default browser]
    B <-->|Loopback HTTP only| W[Waitress and Flask]
    W --> V[Validate request]
    V --> D[Database module]
    D --> S[(SQLite personal records)]
    W --> A[Analytics engine]
    D --> A
    K[Knowledge loader] --> A
    J[Bundled research JSON] --> K
    A --> R[Metrics and rule-based insights]
    R --> W
    W --> T[Jinja templates and chart data]
    T --> B
    D --> BK[Backup and validated restore]
```

One process hosts the application. It binds only to the loopback interface, not 0.0.0.0. Server-side calculations are authoritative; browser-side validation and charting are presentation aids. Flask reads records, calls pure calculation functions, and passes results to templates. JavaScript handles form totals, filters as needed, tooltips, and theme interactions. A separate REST API is unnecessary for this release.

### 4.3 Module boundaries

| Module | Owns | Must not own |
|---|---|---|
| app.py | App creation, routes, request validation coordination, rendering, settings endpoints, safe errors | Statistical formulas or ad hoc SQL |
| database.py | Initialization, schema version, SQL queries, transactions, CRUD, backup/restore | Presentation logic |
| analytics.py | Pure functions for metrics, matched analysis, deterministic insights | Flask request state, SQL, file access |
| knowledge.py | JSON loading, validation, typed/structured pattern and rules | Personal data or network access |
| theme_manager.py | Local theme preference validation, storage and persistence | Database records or statistical calculations |
| server_runner.py | Local Waitress server startup, lifecycle and safe shutdown | Marks computation or presentation logic |
| launch.py (planned) | Windows launcher, resource paths, per-user writable storage, instance guard, port selection and browser launch | Marks computation or database business logic |
| templates/ | Accessible display and forms | Business logic or untrusted HTML |
| static/js/ | Interactive chart and input behavior | Authoritative calculations |

Suggested callable responsibilities (names are planning identifiers, not implemented APIs):
- Database: `init_db`, `list_mocks`, `get_mock`, `create_mock`, `update_mock`, `delete_mock`, `list_institutes`, `get_or_create_institute`, `get_current_goals`, `save_goals`, `list_goal_versions`, `backup_db`, `validate_backup`, `restore_db`.
- Knowledge: `load_knowledge`, `get_active_pattern`, `get_analysis_defaults`, `get_section_strategies`.
- Analytics: `overall_summary`, `moving_average`, `section_summary`, `adjacent_block_change`, `difficulty_summary`, `matched_difficulty_change`, `institute_summary`, `generate_insights`.
- A single query/filter definition should serve history and analytical views so counts do not disagree.

## 5. Project directory

Planned source tree (not generated yet):

```text
mba_cet_tracker/
├── app.py
├── database.py
├── analytics.py
├── knowledge.py
├── launch.py
├── requirements.txt
├── README.md
├── Plan.md
├── .gitignore
├── data/                          # dev-only writable data; ignored in Git
│   └── cet_tracker.db             # created on first development run
├── backups/                       # development backups; ignored in Git
├── knowledge_base/
│   ├── exam_pattern.json
│   ├── syllabus.json
│   ├── analysis_rules.json
│   ├── difficulty_benchmarks.json
│   ├── historical_exam_analysis.json
│   ├── institute_information.json
│   ├── score_percentile_data.json
│   ├── preparation_strategies.json
│   └── sources.json
├── templates/
│   ├── base.html
│   ├── dashboard.html
│   ├── mock_form.html              # shared add/edit
│   ├── mock_details.html
│   ├── history.html
│   ├── analytics.html
│   ├── goals.html
│   └── settings.html
├── static/
│   ├── css/
│   │   ├── style.css
│   │   └── themes.css
│   ├── js/
│   │   ├── app.js
│   │   ├── dashboard.js
│   │   ├── analytics.js
│   │   └── mock_form.js
│   └── vendor/
│       ├── chart.umd.min.js
│       └── Chart.js-LICENSE.txt
├── tests/
│   ├── test_database.py
│   ├── test_analytics.py
│   ├── test_knowledge.py
│   └── test_routes.py
├── docs/
│   └── research/
│       ├── Research.md
│       ├── Methodology.md
│       ├── References.md
│       ├── Limitations.md
│       └── Historical.csv
└── packaging/
    ├── tracker.spec              # PyInstaller bundle specification, later
    └── installer.iss             # Inno Setup installer definition, later
```

Use a root-level small module structure instead of multiple package layers. The installed app uses a per-user writable data directory; it must not write into bundled resources. Do not commit actual databases, backups, logs, or personal settings into source control. Pin tested dependency versions and preserve required third-party licenses. If a tray feature requires a dependency or another module, add it only after confirming its benefit.

Current project structure following Stage 9 functional acceptance:

Virtual environments, Python bytecode caches, Graphify internal
caches and historical graph snapshots are omitted for readability.

Local application databases, backup databases and personal
preferences must remain excluded from version control.

The packaging directory is reserved for Stage 10. No Windows
launcher, executable bundle or installer has been completed yet.

The installed application must separate read-only bundled
resources from writable per-user application data.

## 6. Database and data rules

Exactly three application tables in V1. SQLite schema version can be maintained via PRAGMA user_version; no additional settings or analysis tables required.

### 6.1 institutes

| Column | Type | Constraints and meaning |
|---|---|---|
| id | INTEGER | Primary key |
| name | TEXT | NOT NULL; non-blank; preserve displayed spelling |
| created_at | TEXT | NOT NULL; ISO-8601 timestamp |

Choose existing names using case-insensitive, trimmed lookup; confirm aliases rather than creating duplicate institutes for spacing or case differences. Enforce uniqueness of canonical names (choose deterministic application normalization and a matching DB constraint/index; don't claim SQLite NOCASE handles all Unicode). No automatic merging of ambiguous names.

### 6.2 mock_tests

| Column | Type | Constraints and meaning |
|---|---|---|
| id | INTEGER | Primary key; stable tie-breaker |
| mock_name | TEXT | NOT NULL; non-blank |
| institute_id | INTEGER | NOT NULL; FK institutes(id); prevent deletion of referenced institute |
| test_date | TEXT | NOT NULL; YYYY-MM-DD in user's local calendar |
| difficulty | TEXT | NOT NULL; Easy / Medium / Hard |
| pattern_id | TEXT | NOT NULL; pattern2027 for V1 |
| lr_marks | INTEGER | NOT NULL; integer, 0–60 |
| ar_marks | INTEGER | NOT NULL; integer, 0–10 |
| qa_marks | INTEGER | NOT NULL; integer, 0–40 |
| varc_marks | INTEGER | NOT NULL; integer, 0–40 |
| notes | TEXT | Optional observations; default empty |
| created_at | TEXT | NOT NULL; ISO-8601 creation timestamp |
| updated_at | TEXT | NOT NULL; ISO-8601 edit timestamp |

- Do not store total, percentage, adjusted score, gap, or calculated analytics.
- Enforce marks and difficulty at the database boundary as well as in Python. Use integer/type checks appropriate for SQLite's affinity rules; explicitly reject fractional values in the request validator.
- Store raw marks unchanged. A zero is a score, not missing data.
- Require a completed sitting in the standard 150-mark format; reject 200-mark and incomplete submissions.
- Order chronologically by test_date, then id (stable even for same-day tests). Recompute after backdated edits.
- Warn before creating a probable duplicate using provider, name, date and existing result context. Allow intentional distinct sittings after explicit confirmation; avoid double submissions. Keep retakes as separate intentional records; disclose repeat-paper influence when known. V1 has no separate retake identification field; this is a limitation.
- Never exclude a result simply because its score is low or unusual.
- Use indexes for date/order and institute lookup; add others only if verified necessary.

### 6.3 goals

| Column | Type | Constraints and meaning |
|---|---|---|
| id | INTEGER | Primary key |
| pattern_id | TEXT | NOT NULL; pattern2027 |
| lr_target | INTEGER | NOT NULL; 0–60 |
| ar_target | INTEGER | NOT NULL; 0–10 |
| qa_target | INTEGER | NOT NULL; 0–40 |
| varc_target | INTEGER | NOT NULL; 0–40 |
| effective_at | TEXT | NOT NULL; ISO-8601 timestamp |

- Saving targets creates a new immutable row. Most recent effective_at then id for this pattern is the current goal.
- First run may have no goal; show prompt to set targets, do not seed invented targets.
- All displayed comparisons use today's current goal version, explicitly labeled. Older versions are available as history only; no historical-target switching.
- Total target = sum of all four targets; compute on read.
- Require all four integer target fields when saving. An explicit zero target means no positive goal for that section: omit its goal ratio, deficit priority, and hit rate; keep zero in total. An all-zero total has no meaningful aggregate attainment rate; display unavailable.
- When measuring the all-sections hit rate, evaluate every positive section goal; unavailable if none are positive.
- Do not link mocks to goal IDs in this version: evaluations always use current goals.

### 6.4 Relationships

```mermaid
erDiagram
    INSTITUTES ||--o{ MOCK_TESTS : provides
    INSTITUTES {
      integer id PK
      text name
      text created_at
    }
    MOCK_TESTS {
      integer id PK
      integer institute_id FK
      text mock_name
      text test_date
      text difficulty
      text pattern_id
      integer lr_marks
      integer ar_marks
      integer qa_marks
      integer varc_marks
      text notes
      text created_at
      text updated_at
    }
    GOALS {
      integer id PK
      text pattern_id
      integer lr_target
      integer ar_target
      integer qa_target
      integer varc_target
      text effective_at
    }
```

Pattern IDs are references to read-only JSON, not relational foreign keys. Goals have no direct database FK to mocks because current-goal comparisons apply by pattern.

### 6.5 Data integrity and validation contract

| Input/action | Requirement |
|---|---|
| Name/provider | Trim whitespace, reject blank, limit sensible input lengths; escape on output |
| Date | Valid calendar date, not after today; allow backdating |
| Difficulty | Exact enumerated label; ask user to judge independently of score when possible |
| Marks/targets | Strict whole numbers, inclusive section limits; reject blank, floats, booleans, non-numeric, out-of-range |
| Format | Explicit 2027 full mock confirmation; no guessing denominator from scores |
| Submit | Validate server-side, use DB transaction; success only after commit |
| Edit | Preserve existing identity and creation time; update modification timestamp |
| Delete | Explicit confirmation; use POST; no delete through GET |
| Duplicate | Warn/confirm if likely duplicate; distinguish retakes; no automatic destructive merges |
| Queries | Parameterized SQL; enable foreign keys on every connection |
| Goal update | Insert version, recompute all goal-dependent metrics; no old marks rewritten |
| Error | Explain field or operation, preserve user's valid inputs, never expose raw stack traces |

Use short per-request connections, close reliably, rollback on errors, and handle SQLite locked/unwritable states without dropping records. Timestamps use a consistent machine-readable format. No dedicated analytics table; query and calculate at page load.

## 7. Mathematical analysis engine

This section implements the supplied `Methodology.md` and `analysis_rules.json`, with V1 simplifications explicitly marked. The aim is useful descriptive analysis, not prediction or equating.

### 7.1 Shared definitions

Let sections j be LR, AR, QA and VARC; maximum M = (60, 10, 40, 40). Let x[i,j] be a recorded section mark. Total X[i] = sum_j x[i,j]. Let g[j] be current goal and G = sum_j g[j].

Let n be the number of complete compatible results in the active selection. Sort oldest to newest by test_date then id. Let k = min(5,n) and R be the final k results. Use equal weights across institutes and difficulty levels.

Dashboard defaults to all results. Filters in detailed analytics explicitly define a selected subset; display active selection and sample size so a filtered metric is never mislabeled overall preparation. For difficulty-matched analysis, use the unfiltered multi-difficulty selection (or a date/provider subset still containing sufficient difficulty overlap); disable when a single difficulty is selected.

Store full-precision numbers during computation. Display marks/averages with up to two decimal places; percentages round half up to two where needed; retain denominators. An unavailable value is shown as an em dash with an explanation, not 0.

### 7.2 Overall metrics

| Metric | Formula / definition | Display gate |
|---|---|---|
| Latest score | X[n] | n >= 1 |
| Total mocks | n | n >= 0 |
| Current performance | mean(X in R) | n >= 1; provisional until 5 |
| All-history average | sum(X) / n | n >= 1 |
| Typical score | median(X) | n >= 3 |
| Highest/lowest | max/min(X); date, institute, difficulty; ties | n >= 1 |
| Score percent | 100 × X / 150; label as percent of marks, not percentile | n >= 1 |
| Moving average | mean of last min(5,i) scores at each point i | n >= 1; first four provisional |
| Signed goal gap | current − G | n >= 1 and goal defined |
| Improvement needed | max(0, G − current) | n >= 1 and positive combined goal |
| Goal attainment | 100 × current / G | G > 0 and n >= 1; may exceed 100% |
| Goal hit count | count(X >= G) out of n | G > 0 and n >= 1 |
| Goal hit rate | 100 × hits / n | G > 0 and n >= 5 |
| Recent consistency | sample SD of R | mathematically defined for k >= 2; display from 5 |
| Recent change | mean(last 5) − mean(previous 5) | n >= 10; no overlapping blocks |
| All-positive-sections hit | count of mocks meeting every positive section goal | >= 1 with at least one positive goal; rate at >= 5 |

Sample standard deviation for values y of length m:
```text
mean = sum(y) / m
SD = sqrt(sum((y_i - mean)^2) / (m - 1))
```
A stable low score is not automatically good. Do not define arbitrary good/bad consistency thresholds. Show the actual variability and interpret it descriptively.

### 7.3 Section metrics

Compute every section from actual marks over the same complete mocks and recent window.

| Metric | Formula |
|---|---|
| Recent average a[j] | mean(x[i,j] for i in R) |
| All-history average | mean of section marks over all selected results |
| Share of maximum p[j] | 100 × a[j] / M[j] |
| Goal achievement q[j] | 100 × a[j] / g[j] if g[j] > 0; otherwise unavailable |
| Missing marks d[j] | max(0, g[j] − a[j]) for positive goals |
| Proportional missing marks | 100 × d[j] / M[j] |
| Hit count and rate | count(x[i,j] >= g[j]) / n for positive goals; same display gates as overall |
| Best and worst | extrema of actual section marks |
| Consistency | sample SD of recent section values; display from 5 |
| Fair variability comparison | 100 × section SD / M[j] |
| Section change | last 5 section mean − previous 5 section mean, n >= 10 |
| Strength/weakness | highest/lowest p[j], n >= 3; show ties |

Priority sorts positive goal deficits d[j] descending. Show the proportion of the section maximum as context. Raw marks matter for improving the total; proportional metrics compare different section sizes. A section can have the largest deficit due to an ambitious goal rather than intrinsically low ability. Do not conflate lowest p[j] (observed share) and largest d[j] (goal shortfall).

Total shortfall is not always the sum of section deficits: a surplus in one section can offset a deficit in the overall score. Show both explicitly. The gap of the mean is not the mean of per-mock deficits. A fractional deficit refers to an average, not fractional marks required on an individual test.

### 7.4 Difficulty handling — critical requirements

Difficulty is a subjective label, not a calibrated numerical difficulty estimate. In particular:
- Never add 10 marks to a hard test or subtract marks from an easy test.
- Never change goals based on that label or predefine section-level expected marks.
- Hard 100 versus Easy 110 does not establish which reflects greater ability.
- All valid results contribute equally to primary metrics.
- Show actual difficulty mix and per-difficulty descriptive counts, recent averages (if sufficient), and distributions.
- Institute averages are not tests of the institutes' quality and cannot adjust scores.

### 7.5 Difficulty-matched comparison algorithm

A separate secondary summary compares two groups under the same difficulty composition. It is not an adjusted mark for an individual mock.

1. Require at least 24 eligible mocks; choose the most recent 24 by stable order.
2. Split into consecutive non-overlapping older and newer blocks of 12.
3. Group each block by the three difficulty labels. Decide the grouping before observing the result; V1 uses difficulty only.
4. Retain shared levels with >= 3 observations in each block.
5. Require at least two shared levels and >= 75% retained coverage in each block (9 of 12 each). Otherwise withhold combined matched result and say why. If one level is comparable, optionally show it as a named descriptive category, not as a mixed result.
6. Compute shared pooled weights from retained observations, then apply the identical weights to the older and newer group means.
7. Display raw change, matched change, block dates/counts, included/excluded levels, weights, per-level means/SD and coverage. Show provider-mix changes and note limitations.
8. Never overwrite any original score. Do not chain comparisons using changing reference weights; V1 presents one paired comparison, not a synthetic adjusted time series.
9. Do not apply whole-test adjustment to sections. Provider×difficulty matching can be deferred until adequate history and justified need.

```text
H = eligible shared difficulty levels
w[h] = (n_old[h] + n_new[h]) / sum over H of (n_old + n_new)
B_old = sum over H of w[h] × mean_old[h]
B_new = sum over H of w[h] × mean_new[h]
matched_change = B_new - B_old
raw_change = mean(newer 12) - mean(older 12)
coverage_t = retained observations in block t / 12
```

Example from research:

| Difficulty | Older n | Older mean | Newer n | Newer mean | Shared weight |
|---|---:|---:|---:|---:|---:|
| Easy | 6 | 120 | 3 | 123 | 9/24 |
| Medium | 3 | 110 | 3 | 113 | 6/24 |
| Hard | 3 | 95 | 6 | 98 | 9/24 |

Older raw = 111.25, newer raw = 108, raw change = -3.25. Older matched = 108.125, newer matched = 111.125, matched change = +3. Both blocks have 100% coverage.

Interpretation: all three represented difficulty groups improved, while the newer group contained more hard tests. This is a descriptive matched change and does not prove ability change or exam prediction. Optional uncertainty diagnostic from Methodology.md may be added only with adequate cell variance and a clear interpretation; omit significance badges and unsupported confidence scores.

### 7.6 Institute analysis

Group by confirmed institute ID. Display count, date range, average, best, recent comparable results, and difficulty label mix. A provider with fewer than three mocks has insufficient data for comparative averages on the institute chart; it can still be listed with raw results and a provisional label. No causal quality rankings, provider-wide difficulty classification, or predicted CET percentile.

### 7.7 Metric availability by data size

| Eligible results | Interface behavior |
|---|---|
| 0 | No data; add first mock; goals can still be set |
| 1–2 | Raw results, best, provisional current average, target gaps if set |
| 3–4 | Add median, observed section strengths; all recent metrics provisional |
| 5–9 | Display five-mock average, consistency, hit rates, section priorities |
| 10–23 | Add two-block five-mock raw change |
| 24+ | Attempt matched comparison only if overlap gates pass |

These gates are proposed safeguards, not guarantees of statistical validity. Dates, count, selection, units, and goal version context should be visible.

### 7.8 Worked reference fixture

Use this fixture in automated analytics tests:

| Mock | Provider | Level | LR | AR | QA | VARC | Total |
|---|---|---|---:|---:|---:|---:|---:|
| 1 | A | Hard | 40 | 6 | 24 | 30 | 100 |
| 2 | B | Easy | 44 | 8 | 27 | 31 | 110 |
| 3 | A | Medium | 46 | 7 | 28 | 32 | 113 |
| 4 | B | Hard | 43 | 8 | 25 | 31 | 107 |
| 5 | A | Easy | 47 | 9 | 31 | 33 | 120 |

Goals = (45,8,30,32); total G=115.

| Section | Mean | % maximum | % goal | Missing marks | Hits |
|---|---:|---:|---:|---:|---:|
| LR | 44 | 73.33 | 97.78 | 1 | 2/5 |
| AR | 7.6 | 76 | 95 | 0.4 | 3/5 |
| QA | 27 | 67.5 | 90 | 3 | 1/5 |
| VARC | 31.4 | 78.5 | 98.13 | 0.6 | 2/5 |

Total mean 110, median 110, best 120, worst 100, sample SD 7.3824... marks, attainment 95.65%, 1/5 total target hits (20%), overall gap 5; mean nonnegative per-mock shortfall 6 (optional, not displayed as the primary gap). QA is top improvement priority and lowest observed percent maximum; VARC is highest observed percent maximum.

## 8. Recommendation engine

Use rules and the local research knowledge base, no AI. Give a short, factual observation together with its basis, sample period and limitation if relevant.

| Trigger | Example insight |
|---|---|
| Positive section deficit | QA needs 3 additional marks on average to meet its target. |
| Largest priority | Prioritize QA review; its deficit contributes the largest share of missing section marks. |
| Goal attained overall but section missed | Overall goal achieved; QA remains below its own target. |
| Recent comparison positive/negative | Recent raw average rose/fell by X marks vs previous five. |
| Difficulty/provider mix changed | Mock composition shifted; raw changes may partly reflect test selection. |
| Matched result available | Under the same difficulty mix, observed recent performance changed by X marks; show coverage. |
| Match not available | Need two blocks of 12 with adequate shared difficulty groups. |
| Variation | Recent sample SD is X marks; review fluctuations alongside score level. |
| No goal | Set section targets to calculate improvement requirements. |
| Weak-section recommendation | Consult the provider review; identify whether errors are due to knowledge, timing or misreading; select a relevant routine from preparation_strategies.json. |

Use measured section data only. Never infer weakness in algebra, geometry, vocabulary, accuracy, speed, topic mastery, exam readiness, or probability of admission from totals alone. Do not present any generic advice as a diagnosis. Limit dashboard to the most useful 2–4 distinct insights, with details on Analytics.

## 9. User interface design

### 9.1 Visual system

Professional, restrained analytical dashboard. Approved navigation: Dashboard, Add Mock, Mock History, Analytics, Goals, Settings. Desktop sidebar with current page highlighting, page heading, theme selector, and content panels; smaller viewport gets a collapsible sidebar. Reuse a single base template, consistent cards and charts, typography, spacing, focus outline, and form controls.

- Prefer system fonts for offline reliability; no CDN fonts or assets.
- Strong hierarchy: key metrics, evidence chart, actions, then interpretation.
- Avoid decorative text, unnecessary badges and animation.
- All chart axes, tooltips, legends and values must be legible.
- Use labels, shapes, line styles, numbers or patterns in addition to color (especially difficulty and positive/negative trends).
- Accessible keyboard navigation, focus visibility, semantic markup, form labels, validation feedback, and text/table alternatives for chart data.
- Minimize transitions; honor reduced-motion preference. Responsive layout without horizontal clipping other than contained scrollable wide tables.

### 9.2 Four required themes

| Theme | Main background | Primary text | Accent example | Intent |
|---|---|---|---|---|
| Light | #F8FAFC | #1E293B | #2563EB | Neutral professional default |
| Dark | #111827 | #F1F5F9 | #38BDF8 | Readable low-glare view |
| High contrast light | #FFFFFF | #000000 | #0039A6 | Strong boundaries and readable labels |
| High contrast dark | #000000 | #FFFFFF | #FACC15 | High contrast text and controls |

Examples, not validated final palettes. Verify all actual state combinations, chart colors and focus controls. Aim for WCAG AA contrast (4.5:1 normal text, 3:1 large text/UI graphical elements where applicable); high contrast themes should use stronger contrast wherever practical. No claim of formal accessibility certification.

Implement one shared CSS layout in style.css and design tokens in themes.css. Use variables for surface, text, muted text, borders, accent, success/warning/error, charts and focus. Switching theme updates charts without mutating data. Persist selection across restarts. **Planning clarification:** use per-user settings.json as authoritative theme storage (browser cache/localStorage optional) so changing fallback localhost ports does not reset it; an earlier proposal used localStorage alone. Default light, allow all four; no theme-specific HTML copies.

## 10. Pages, routes, and workflows

### 10.1 Navigation and route contract

| Method | Route | What it does |
|---|---|---|
| GET | / | Combined dashboard |
| GET, POST | /mocks/add | Add result and return to dashboard/history |
| GET | /mocks | Search, filters, sorting, pagination if needed, two-mock selection |
| GET | /mocks/<id> | Detailed result |
| GET, POST | /mocks/<id>/edit | Shared form with existing values |
| POST | /mocks/<id>/delete | Confirm deletion |
| GET | /analytics | Consolidated Overall Analytics with cohort filters, descriptive statistics, score trends and difficulty-aware goal progress |
| GET, POST | /goals | Current targets, update, history |
| GET, POST | /settings | Settings and theme persistence |
| POST | /backup | Create consistent local backup |
| POST | /restore | Validated preview then confirmed restore |
| POST | /settings/theme | Optional small endpoint for header theme updates |

A two-mock comparison can use selected IDs on /mocks or /analytics without adding a new main page. Use server-rendered query parameters or minimal local JavaScript for filters. On successful mutations, use POST/redirect/GET to prevent accidental duplicate submissions. Return safe not-found errors for invalid IDs, validation errors for bad submissions and friendly recoverable error pages.

### 10.2 Dashboard (default home)

Purpose: understand preparation quickly, combined across every compatible institute and difficulty.

```text
┌──────────────┬───────────────────────────────────────────┐
│ CET Tracker  │ Dashboard                    Theme   Add  │
│ Dashboard    ├──────────┬──────────┬────────┬────────────┤
│ Add Mock     │ Current  │ Best     │ Mocks  │ Total goal │
│ Mock History ├──────────┴──────────┴────────┴────────────┤
│ Analytics    │ Goal progress and improvement needed      │
│ Goals        ├───────────────────────────────────────────┤
│ Settings     │ Actual scores + 5-mock mean + target line │
│              ├──────────────────────────┬────────────────┤
│              │ Four section bars        │ Priorities     │
│              │ actual/max/target/deficit│ and insights   │
│              ├──────────────────────────┴────────────────┤
│              │ Recent change / consistency / mix context │
└──────────────┴───────────────────────────────────────────┘
```

- Current performance card = latest up-to-five mocks, not last score; show denominator and n.
- Best, total completed, current overall target and marks required; latest score separately where helpful.
- Goal attainment bar (cap bar visually at 100%, display actual numeric attainment even above 100%).
- Line chart: raw totals with distinct difficulty marker shapes/colors; trailing-five mean; current target line if set. Tooltip shows date, mock, institute, difficulty, total; first four mean points provisional.
- Four normalized section bars (0–100% of section maximum) with goal marker and raw average, target, and deficit. Do not display an invented target when none exists.
- Recent previous-five comparison and consistency when eligible.
- Priorities sorted by missing marks; display total target gap separately from sum of section deficits.
- Short deterministic insights, difficulty composition and metric availability summaries.
- Applicable difficulty-specific goal markers and a separate General reference target.
- Combined section deficits, improvement priorities and consistency statistics.
- Advanced difficulty-matched calculations remain available in the analytical engine but do not have a dedicated interface.
- Default all results, no forced difficulty separation. Dashboard must show when no goals, no mock results, or insufficient data.
- Add mock button and routes to detailed analysis.

Illustrative UI values from planning: current 115/150, best 123, ten mocks, goal 130, attainment 88.46%, improvement needed 15; section averages (47,8,27,33), section goals (52,9,34,35), deficits (5,1,7,2), priority QA then LR then VARC then AR. These are sample values only, not initial seeded personal data.

### 10.3 Add/Edit Mock

- Header references MAH MBA/MMS CET 2027, full mock only, 150 max.
- Required: mock name, institute, test date, overall difficulty, LR, AR, QA, VARC. Notes optional.
- Institute search/select existing providers, add new provider without leaving page; prefilled names from research may be offered as suggestions but do not seed fake results.
- Date defaults to today but can be edited. Difficulty must be explicitly selected; encourage labeling independent of actual marks.
- Section labels show maxima 60,10,40,40. Auto-calculate preview total and percent only when all marks valid.
- Inline validation and consolidated server failure message; keep entered values. Saving must require complete entries and duplicate handling.
- Edit shares form, prefilled, preserves original ID.
- Submit, cancel, back to appropriate page; no file uploads.

### 10.4 Mock History and detail

- Columns: date, mock name, institute, difficulty, raw total, target gap (if defined), actions. Show section values in detail/expanded row.
- Search by mock name and institute, filters by provider, difficulty, date range, recent count if useful, sorting by date and score.
- Default latest first on history; calculations still use ascending chronological order.
- View details including raw four marks, total, current goal comparison, date, notes and metadata.
- Edit, delete with explicit confirmation; show empty/no-match state.
- Select two results to compare original totals and four section values side by side, including date/difficulty/provider and current target gaps. Show raw differences only, do not imply calibrated performance ordering across difficulties.
- No auto-exclusion of low scores.

### 10.5 Analytics

Analytics provides a single consolidated Overall view containing:

- Raw score trends and moving averages.
- Recent and historical means, median, highest and lowest scores.
- Recent sample standard deviation.
- Non-overlapping recent-five versus previous-five comparison.
- Current difficulty-specific goals and General fallback.
- Goal attainment, signed gaps and improvement requirements.
- Overall and all-positive-section goal hit counts and rates.
- Goal coverage and accessible chart data tables.

Filters include institute, difficulty, inclusive date range,
date presets and recent mock count.

Filters define the selected cohort before calculations begin.
All selected records retain their original recorded marks.

Separate Sections, Difficulty, Difficulty-matched and Institutes
analytics interfaces are excluded from the initial release.
Existing analytical engine functions are retained.

The Dashboard remains the primary source of combined preparation
statistics, section priorities, difficulty composition and insights.

### 10.6 Goals

- Four independent profiles: General, Easy, Medium and Hard.
- Each profile contains four exact whole-number section targets.
- Targets use the same maximum marks as the examination sections.
- Overall target and percentage are calculated automatically.
- Difficulty-specific targets take precedence over General.
- Missing difficulty-specific targets use General fallback.
- Explicit zero targets never trigger fallback.
- Each save creates a new immutable goal version.
- Each profile displays its own independent read-only history.
- Current applicable goals are used when evaluating historical mocks.
- General statistics include all compatible mock difficulties.
- Specific profile statistics include only the corresponding difficulty.
- Missing targets and explicit zero targets remain distinguishable.
- Goal attainment measures personal target achievement, not
  statistically calibrated examination ability.

### 10.7 Settings

The Settings page provides:

- Persistent appearance and theme preferences.
- Application version and database schema version.
- Read-only examination configuration.
- Database, backup and preferences file locations.
- Manual Backup Now action.
- Managed backup listing.
- Read-only backup selection and restore preview.
- Explicit restore confirmation and cancellation.
- Recovery backup access.
- Instructions for copying backups outside the device.
- Explicit application shutdown.

Restore previews compare current and backup record counts,
applicable goal profiles and saved goal versions.

All destructive operations require appropriate confirmation
and server-side validation.

Windows launcher integration and operating-system-level
application controls remain pending until Stage 10.

## 11. Application lifecycle and offline operation

### 11.1 Start sequence

1. Determine read-only bundled resource path vs writable per-user data path.
2. Acquire a single-instance guard; if already running and verified, bring existing page forward/open its browser URL rather than start another process.
3. Initialize logging, database schema and validate existing DB; never reset a damaged/old database silently.
4. Load and validate knowledge files and preferences.
5. Start Waitress bound to 127.0.0.1. Proposed port 8765; if occupied, reserve an available loopback port safely (do not open an unrelated service).
6. Wait for a local health response identifying this app before opening the default browser; handle browser launch failure by displaying the correct local URL.
7. Run until explicit exit; close connections and stop accepting requests on shutdown.

**Current implementation — Stage 9.7:**

- The application runs through a local Waitress server.
- Server binding is restricted to the loopback interface.
- Requests are checked for valid local Host and Origin information.
- Application request serialization protects restoration and shutdown.
- Explicit shutdown is available through Settings.
- Closing a browser tab does not shut down the application.
- Terminal shutdown and application restart have been verified.
- Database records, backups and preferences persist after shutdown.

**Planned Stage 10 launcher sequence:**

The following sequence describes the remaining standalone
Windows launcher integration.

Optionally implement a small tray controller with Open Dashboard, Backup, Open Data Folder, About and Exit. If a tray dependency or lifecycle complexity proves disproportionate, provide a minimal launcher window/explicit shutdown mechanism as a reviewed alternative. Closing a browser tab is not shutdown. Do not silently leave an unidentifiable server process running.

### 11.2 Offline runtime and security

- Bundle Python runtime, Flask dependencies, Waitress, templates, local JS/CSS/vendor licenses and research files.
- No CDN, external HTTP requests, analytics/telemetry, fonts, auto-updates or network-bound page content.
- Only loopback address; never bind publicly. No remote access or login UI.
- Localhost is not automatically immune to browser-origin attacks. Protect state-changing POST forms using session CSRF token, restrict accepted host/origin as appropriate, validate inputs, escape HTML and safely serialize chart JSON. Keep secret generated locally, not global/fixed.
- Restrict backup preview and restoration to validated managed backup files. Reject path traversal, invalid filenames, incompatible databases and non-standalone backup files.
- No shell execution from user-controlled notes/name/institute, formulas, or filenames.
- Limit logs to relevant operational errors; avoid full personal marks/notes, cookies, secrets, and external reporting.
- Local files are not inherently encrypted or protected from other users with OS access. Use ordinary Windows account/folder permissions and optionally copy backups to a trusted drive; do not claim encryption.

## 12. Backup, restore, and privacy

Status: Implemented and functionally accepted in Stage 9.

### 12.1 Backup policy

| Type | Behavior |
|---|---|
| Manual | Created explicitly through Settings |
| Automatic | At most once per local day when eligible database changes occur |
| Pre-restore | Mandatory verified recovery backup before restoration |
| Pre-migration | Verified recovery backup before supported schema migration |
| Automatic retention | Retain the latest seven automatic backups |
| Manual and recovery retention | Excluded from automatic backup pruning |

Backup implementation requirements:

- Use SQLite's backup API to create consistent database snapshots.
- Preserve committed WAL data where applicable.
- Generate unique timestamped backup filenames.
- Validate backup integrity, schema and foreign key consistency.
- Prevent unnecessary automatic backups of unchanged data.
- Prevent repeated automatic backups on the same day.
- Preserve manual, recovery and unrelated files during retention.
- Prevent incomplete backup files from being reported as successful.
- Never modify the original database during backup creation.

### 12.2 Restore preview

The application provides a read-only preview of a selected
managed backup.

The preview includes:

- Backup filename, timestamp and size.
- Current and backup database record counts.
- Signed differences in institute, mock and goal counts.
- Independent General, Easy, Medium and Hard goal profiles.
- Current and backup section targets.
- Current and backup goal version counts.
- Explicit distinction between missing and zero targets.
- Schema compatibility information.
- Legacy schema migration information where applicable.

Opening a restore preview must not modify the current database,
modify backup contents or create an automatic backup.

Corrupt, invalid, incompatible and non-standalone backup files
must be rejected.

### 12.3 Guarded restoration

The restoration sequence is:

1. Select an existing managed backup.
2. Validate the backup and display the read-only preview.
3. Present the restore confirmation dialog.
4. Require explicit destructive-action confirmation.
5. Verify the confirmation token and preview state.
6. Reject stale or changed restoration requests.
7. Serialize database-accessing application requests.
8. Create and verify a pre-restore recovery backup.
9. Restore the selected database safely.
10. Validate the resulting database.
11. Recover the original state if restoration fails.
12. Redirect to the application after successful restoration.

Restoration replaces the selected application database state.
It does not merge records.

Successful restoration preserves the selected backup file.

Repeated submissions and outdated restoration confirmations
must not cause unintended restoration operations.

### 12.4 Recovery and verification

Recovery requirements:

- Mandatory pre-restore recovery snapshot.
- Exact verification of restored application records.
- SQLite integrity and foreign key validation.
- Recovery from interrupted restoration.
- Preservation of existing legitimate backup files.
- Preservation of applicable goal profiles and histories.
- Safe restoration from a previously generated recovery backup.

Stage 9 acceptance verified restoration between two independent
database states and recovery back to the original state.

### 12.5 Privacy and storage

- All personal records remain on the local computer.
- No cloud synchronization or external backup service.
- Local database and backup files are not encrypted.
- User preferences are stored locally.
- Database files, backups and personal preferences are excluded
  from source control.
- Users should maintain independent backup copies on another
  trusted storage device.
- Same-device backups do not protect against complete device
  failure or loss.

Windows installation, upgrade and uninstall must preserve
personal data by default. These packaging-specific guarantees
remain subject to Stage 10 verification.

## 13. Windows packaging

**Confirmed distribution: Option B, standalone Windows application.** Source development happens normally; final users do not need separate Python or packages installed.

Proposed delivery: PyInstaller one-folder mode, Inno Setup installer, Waitress local server, desktop shortcut. Initial target Windows 10/11 x64; support must be tested, not assumed. Build tool and dependency versions need to be selected and pinned during implementation. Windows executable should be built/tested on Windows, not assumed cross-compilable from a different OS.

### 13.1 Installed layout

```text
C:\Program Files\MBA CET Tracker\
├── MBA CET Tracker.exe
└── _internal\
    ├── Python runtime and dependencies
    ├── templates\
    ├── static\
    └── knowledge_base\
```

Proposed per-user writable location:

```text
%LOCALAPPDATA%\MBA CET Tracker\
├── data\
│   └── cet_tracker.db
├── backups\
│   └── <category>_YYYY-MM-DD_HHMMSS.db
├── settings.json
└── logs\
    └── app.log
```

- No writes to Program Files by normal application execution.
- Installer may require elevated install permissions; normal use does not.
- Include read-only assets and license notices in bundle. First start creates user data if absent; installer must not bundle or seed anyone's real mock result database.
- Verify runtime can locate resources in development and bundled contexts.
- Upgrades replace only program resources, maintain personal data, and migrate SQLite safely if needed.
- Uninstall removes installed resources, not personal data by default.
- Installation and normal operation should be possible offline from the provided package. Fetch dependencies/build tools during development, not end-user startup.
- Code signing availability is not assumed; an unsigned installer may trigger Windows warnings. Do not instruct users to disable antivirus or security features.

### 13.2 Release artifacts

- Tested standalone installer (planned name e.g. MBA_CET_Tracker_Setup.exe).
- Versioned application source and dependency manifest for development.
- README covering install, start/exit, theme switch, data location, backup, restore, upgrade and uninstall.
- Research snapshot provenance and license notices.
- Test results and known limitations.

A tray controller, installer signing, port fallback and installer permission behavior require actual Windows verification. No package has been generated yet.

## 14. Development roadmap

Build in small reviewable stages. Keep the user as developer/decision-maker: show changes, reasoning, test result, and unresolved items at each gate; do not expand scope silently.

### Stage 1 — Bootstrap and project setup
- Establish source tree, environment, requirements, Git exclusions, version and README.
- Copy all 14 research files into planned locations without rewriting contents.
- Start a minimal local Flask page, verify local resource loading and no remote dependencies.
- **Done when:** startup works in development and source files are accounted for.

### Stage 2 — Database foundation
- Define schema and schema version, foreign keys, constraints, stable ordering and indexes.
- Implement safe initialization, institute lookup/create, goals versioning, mock CRUD.
- Handle missing/invalid DB and transactions safely.
- **Done when:** temp-db tests prove CRUD, invalid-input rejection, duplicate warning and persistence; no real data used.

### Stage 3 — Knowledge base
- Parse and validate JSON schemas, source references, active pattern, bounds and disabled benchmarks.
- Provide read-only pattern/rules/strategies to app.
- **Done when:** valid snapshot loads, invalid pattern/id/source fixtures fail safely.

### Stage 4 — Analysis engine
- Implement totals, recent/all-history stats, section goals/deficits/hits, moving average, variability, adjacent raw comparison.
- Implement difficulty distributions and weighted matched comparison with all gates.
- Add institute summaries and deterministic insights.
- **Done when:** fixtures reproduce Methodology.md, edge cases are covered and no marks are mutated.

### Stage 5 — Shared frontend and themes
- Build base layout, sidebar, forms, cards, styles and four theme tokens.
- Bundle Chart.js and local resources. Theme settings persistence.
- Check keyboard navigation, focus and contrast; use chart labels and text alternatives.
- **Done when:** all four themes are legible, consistent, persistent and work offline.

### Stage 6 — Mock and goal management
- Add/edit/details/history forms, institute selection, live total, duplicate confirmation, filters, delete dialog, two-record comparison.
- Current goal edit/save with history and recalculated overall target.
- **Done when:** real browser workflows and route tests confirm data changes and goal updates are correct.

### Stage 7 — Dashboard
- Implement combined cards, raw chart, moving average, goal markers, section bars, priorities, insights and empty states.
- Ensure n, range, units, current-goal label and provisional states are visible.
- **Done when:** all metrics agree with fixed fixtures and edits are reflected without stale cached results.

### Stage 8 — Analytics

- Stage 8.1: Shared filter infrastructure.
- Stage 8.2: Overall performance statistics.
- Stage 8.3: Interactive charts and difficulty-aware goal analytics.
- Stages 8.4–8.7: Skipped by approved scope revision to prevent
  unnecessary interface complexity.
- Stage 8.8: Final integration and acceptance.

**Done when:** the consolidated Analytics view is fully functional,
all filters and mathematical eligibility rules are verified,
all regression tests pass, and production data remains protected.

### Stage 9 — Data protection and settings

Status: Functional implementation and acceptance completed.

- Stage 9.1: SQLite backup foundation.
- Stage 9.2: Automatic backup policy and retention.
- Stage 9.3: Backup selection and read-only restore preview.
- Stage 9.4: Guarded restoration backend and recovery.
- Stage 9.5: Restore confirmation and browser integration.
- Stage 9.6: Settings and manual backup management.
- Stage 9.7: Local server protection and safe shutdown.
- Stage 9.8: Final integration and functional acceptance.

Acceptance results:

- All 763 automated tests passed.
- Backup creation and retention verified.
- Read-only restore previews verified.
- Invalid, corrupt and stale restore requests rejected.
- Exact restoration and recovery verified.
- All four themes and offline operation verified.
- Safe server shutdown and restart verified.
- Database integrity and foreign key checks passed.
- Production database, settings and existing backups remained unchanged.

Remaining closure activities:

- Final documentation synchronization.
- Graphify regeneration and review.
- Final Git checkpoint and push.

### Stage 10 — Windows launcher and packaging

Status: Pending.

Objective:

Provide a standalone Windows application that does not require
the end user to install Python or manually start a web server.

Planned implementation:

- Separate bundled resources from per-user writable data.
- Establish reliable application startup and logging.
- Implement single-instance protection.
- Implement safe loopback port selection and conflict handling.
- Verify application identity and readiness before browser launch.
- Handle browser-launch and startup failures safely.
- Integrate the existing Waitress server and shutdown mechanism.
- Create a PyInstaller one-folder executable bundle.
- Create an Inno Setup Windows installer.
- Verify installation and execution without a separate Python installation.
- Verify completely offline operation.
- Verify update, reinstall and uninstall behavior.
- Preserve personal records, preferences and backups.

Packaging-specific dependencies shall be introduced only when
required and approved.

A tray controller remains optional and is not a mandatory
release requirement.

**Done when:** the standalone application can be installed,
started, used, restarted and safely stopped on a supported
Windows machine without separately installed Python.

Application updates and normal uninstallation must preserve
personal data.

### Stage 11 — Final acceptance and delivery
- Run full automated suite, inspect all pages and four themes at desktop and narrow widths.
- Exercise offline workflow with network disconnected, data migration, backup/restore and app relaunch.
- Reconcile release against research snapshot and official pattern before declaring it current; document unresolved source limitations.
- **Done when:** all mandatory acceptance tests pass; any remaining limitation is disclosed with user approval. Deliver installer, source, README and test summary.

## 15. Testing and acceptance

### 15.1 Automated tests

| Suite | Required coverage |
|---|---|
| test_database.py | Empty init, FKs, legal endpoints of marks/goals, reject invalid/missing/fractional marks, ordering, institute reuse, distinct sittings, edit/delete, goal version persistence, reopen DB, backup/restore integrity |
| test_knowledge.py | Valid supplied snapshot, missing/invalid JSON, missing source reference, duplicate ID, wrong section count/sum, disabled benchmarks |
| test_analytics.py | Worked 5-mock fixture; 0/1/2/3/4/5/9/10/23/24 result gates; zero goals; unset goals; ties; identical marks SD 0; mixed composition; insufficient overlap; 2 eligible groups; coverage threshold; no arbitrary adjustments |
| test_routes.py | Forms, CSRF, invalid route IDs, GET not destructive, filter/date/range semantics, success redirects, theme persistence, current goals and history, empty states, restore failure |
| test_backup.py | Consistent SQLite snapshots, unique filenames, validation and source preservation |
| test_backup_policy.py | Automatic backup eligibility, daily limits, retention and safe pruning |
| test_automatic_backup_routes.py | Application integration of automatic backup creation |
| test_restore_preview.py | Standalone backup validation and read-only record comparison |
| test_restore_preview_routes.py | Backup selection, preview rendering and invalid selection protection |
| test_restore.py | Guarded restoration, exact recovery and rollback |
| test_restore_routes.py | Restore confirmation, CSRF protection, stale tokens and refresh safety |
| test_manual_backup_routes.py | Manual backup creation, success redirects and failure handling |
| test_shutdown_routes.py | Shutdown confirmation, local request protection and shutdown state |
| test_server_shutdown.py | Actual Waitress server startup and graceful shutdown |

### Current automated regression baseline

| Development milestone | Passing tests |
|---|---:|
| Stage 6 | 451 |
| Stage 6.7 | 568 |
| Stage 7 | 610 |
| Stage 8 | 640 |
| Stage 9.1 | 652 |
| Stage 9.2 | 670 |
| Stage 9.3 | 695 |
| Stage 9.4 | 718 |
| Stage 9.5 | 738 |
| Stage 9.6 | 750 |
| Stage 9.7 | 763 |
| Stage 9.8 | 763 |

All 763 automated tests passed at the Stage 9.8 acceptance gate.

Future implementation must retain existing regression coverage
unless a previously approved requirement has intentionally changed.

All database mutation and restoration tests must operate on
isolated temporary databases.

Production databases, settings and backups must never be used
as destructive test fixtures.

Tests use synthetic fixtures and temporary databases, not the user's data. No external network. Compare float results with tolerance, check display rounding separately. Include explicit check that goals updated later do not alter stored mock rows. Verify previous-five versus current-five comparison uses non-overlapping records and matched 12+12 uses the latest 24 chronologically.

### 15.2 Manual/UI tests

- Add a full valid mock, then edit its section mark, check total and analytics everywhere.
- Try blank, negative, decimal, over-maximum and invalid-date entries; field and server both reject.
- Confirm zero marks save; zero goal yields undefined ratio; missing goal hides gap metrics.
- Save new goal, verify old version retained and history uses current goal.
- Verify all results included by default; choose filters, verify counts/period and chart labels.
- Verify initial 0–4, 5, 10 and 24+ result states; test insufficient match overlap.
- Test difficulty-matched fixture gives raw minus 3.25 and matched plus 3.
- Keyboard navigation, error focus, labels, readable chart tooltips/legends/alternatives; high-contrast themes distinguish data without color alone.
- Check light/dark/high-contrast light/high-contrast dark on dashboard, form, history, analytics, goals, and settings.
- Resize desktop and narrow view; no clipped text, inaccessible controls or unusable table.
- Create backup, change data, restore old backup, confirm restore preview and automatic safety backup; reject corrupt/incompatible file.
- Disconnect network, reload all pages and perform core operations; verify no remote requests.
- Simulate port conflict, duplicate launch, browser failure, invalid DB, unwritable directory, close and relaunch.
- Verify clean Windows install with no separately installed Python; update and uninstall leave personal data as designed.

### 15.3 Release checklist (not yet run)

- [ ] Standalone Windows installer works on supported target machine.
- [ ] All application pages, assets, analysis and backup work with internet disconnected.
- [ ] SQLite records persist through restart and upgrade/reinstall.
- [ ] All compatible 2027 results contribute to the default combined analysis.
- [ ] Mathematics matches the supplied research fixtures.
- [ ] No unsupported score bonus, readiness score, official percentile prediction, or topic diagnosis.
- [ ] All four professional themes render consistently and pass practical accessibility checks.
- [ ] Duplicate warnings, edit/delete confirmations, and validation protect personal records.
- [ ] Current-goal comparisons and saved goal history behave as agreed.
- [ ] Backup and restore recover test data; failure never destroys current data.
- [ ] Local server loopback only; mutation safeguards and safe shutdown verified.
- [ ] All research files and sources are accounted for; limitations remain visible.
- [ ] User reviews the release, test summary, and any remaining known issues.

## 16. Risks, deferred features, and review gates

| Risk / limitation | Handling |
|---|---|
| Official exam rules may change | Recheck current official brochure/corrigendum before release; keep pattern version and sources |
| Subjective difficulty and provider mix | Combine raw results, disclose mix, use matched comparison only when eligible |
| Small or non-independent samples | Provisional states, count/coverage, no causal or significance claims |
| Topic/accuracy/speed unavailable | Do not infer from section totals; general review suggestions only |
| Same paper retakes | Warn about duplicates and preserve distinct sittings; explicit retake metadata deferred |
| Old 200-mark paper accidentally entered | Require 2027 full-mock confirmation; enforce maxima; no automatic conversion |
| Data loss / update conflicts | Per-user data, transactional writes, backup before migrations/restore, recovery process |
| Localhost attack surface | Loopback binding, CSRF and origin/host checks, safe file/SQL handling |
| Theme across fallback ports | Persist preference in local settings rather than relying solely on browser origin |
| Windows dependencies and installer warnings | Test on clean Windows, disclose signing and supported versions |
| Excess complexity | Avoid speculative layers, APIs, accounts, advanced statistical models or dashboard customization |

Deferred explicitly: automatic difficulty equating, Z-scores or cohort percentiles, historical-goal toggle, 200-mark support, provider×difficulty matching, advanced slope/outlier/EMA metrics, time/accuracy tracking, topic tracking, remote sync, reports/export, and multi-user support. The research covers several of these as possibilities; none is required for V1. Revisit only with genuine evidence or a clear user requirement.

### Original planning summary (historical baseline)

The following summary records the original planning state on 20 December 2026. Current implementation progress is recorded in the document header and the subsequent amendment.

The user has approved the core requirements, 2027-only pattern, current targets with history, combined analysis, six UI pages, professional four-theme design, and standalone Windows distribution. The architecture, three tables, formulas, routes, backup policy, launcher details, and build sequence above are the proposed implementation baseline.

This document consolidates planning, not working software. No code, database, installer or tests have been implemented yet. Research source URLs were preserved from the supplied archive, not independently reverified here. Packaging choices (PyInstaller, Inno Setup, Waitress), seven automatic backups, optional tray controller, preferred port, file paths and settings persistence refinements are technical proposals to verify during development.

**Next action after approval:** Stage 1 only — initialize the project, preserve the research snapshot, establish dependency versions and a minimal local application. Review and verify that stage before beginning database implementation.

## 17. Approved amendment — Difficulty-specific goal profiles

Approved: 2026-12-29

### 17.1 Scope change

The application shall support four independent personal goal profiles:

- General
- Easy
- Medium
- Hard

This amendment supersedes the conflicting fixed-goal restrictions
in sections 1.3, 6.3, 7.4 and the corresponding goal-dependent
requirements elsewhere in this specification.

All unrelated architectural decisions remain unchanged.

### 17.2 Goal profile rules

Each profile shall contain:

- Logical Reasoning target: 0–60
- Abstract Reasoning target: 0–10
- Quantitative Aptitude target: 0–40
- Verbal Ability and Reading Comprehension target: 0–40

Targets must be whole numbers.

The overall target shall be calculated as the sum of the four
section targets.

Targets shall be manually configured by the user.

No automatic difficulty-based target generation is permitted.

Each profile shall maintain independent, immutable, timestamped
goal version history.

### 17.3 Applicable goal resolution

For each mock result:

1. Identify the recorded difficulty.
2. Retrieve the current goal for that difficulty.
3. If no difficulty-specific goal exists, retrieve the current
   General goal.
4. If neither exists, display goal-dependent metrics as unavailable.

An explicitly saved zero target is valid and must not trigger
fallback.

The interface shall identify the applicable goal profile and
clearly indicate when the General fallback is being used.

Historical goal versions shall remain read-only.

All evaluations shall use current applicable goals.

### 17.4 Database architecture

Migrate SQLite schema version 1 to version 2.

Retain the existing application tables:

- institutes
- mock_tests
- goals

Extend the goals table with:

goal_scope TEXT NOT NULL

Allowed values:

- General
- Easy
- Medium
- Hard

Existing goal records shall be migrated to General.

Preserve all existing:

- Mock records
- Institute records
- Goal records
- Primary keys
- Marks and targets
- Creation and modification timestamps
- Goal effective timestamps

Migration must be transactional and preceded by a verified
safety backup.

Failed migration must not destroy or replace existing data.

The current goal shall be selected by pattern_id and goal_scope,
ordered by effective_at and id.

### 17.5 Mock comparison

Allow comparison of any two valid mock results, including
results with different difficulty labels.

Retain existing comparison criteria:

- Raw section marks
- Raw total marks
- Percentage of maximum marks
- Chronological ordering
- Raw score differences
- Percentage-point differences

Add:

- Applicable goal profile
- Applicable section targets
- Applicable overall target
- Signed section and overall goal gaps
- Goal attainment
- Difference in goal gaps
- Difference in goal attainment

Goal attainment is calculated as:

100 × actual marks / applicable target

Goal attainment is unavailable when the corresponding target
is zero or unset.

Goal attainment may exceed 100%.

Personal goal attainment must not be presented as a calibrated
difficulty-adjusted score or examination ability estimate.

### 17.6 Combined analytics

All valid compatible mock results shall continue to contribute
to combined raw performance metrics.

Keep the General target as a separate preparation reference.

Difficulty-specific evaluations shall use the applicable goal
of each individual mock before aggregation.

When aggregating goal-dependent metrics:

- Use the same eligible records for observed and target averages.
- Display the number of eligible records.
- Distinguish unavailable targets from explicit zero targets.
- Exclude zero targets from ratio and positive-target hit rates.
- Preserve existing research-based sample-size requirements.
- Distinguish overall goal gaps from individual section deficits.

The existing difficulty-matched period comparison algorithm
shall remain unchanged.

### 17.7 User interface

Add a goal profile selector to the existing Goals page.

Each profile shall provide:

- Current section targets
- Calculated overall target
- Percentage of maximum
- Recent relevant section averages
- Goal gaps
- Editable target form
- Independent goal version history

The General profile shall retain combined performance statistics.

Specific difficulty profiles shall display performance statistics
for their respective difficulty.

Mock History, Mock Details and the two-mock comparison shall
display applicable goal information.

The Dashboard and Analytics stages shall incorporate both
combined raw statistics and difficulty-specific goal evaluation.

Retain all four existing themes.

### 17.8 Research limitations

Difficulty-specific targets are personal performance expectations
configured by the user.

They are not research-established difficulty benchmarks.

Do not modify actual mock marks.

Do not introduce:

- Difficulty bonuses
- Score multipliers
- Unsupported normalization
- Artificial adjusted marks
- Automatic difficulty-based target generation
- Examination readiness probabilities

Preserve all 14 original research files without modification.

### 17.9 Development sequence

Stage 6.7 shall be completed before Stage 7.

The implemented development sequence is:

- 6.7.1: Specification amendment and database migration.
- 6.7.2: Goal profile storage and retrieval.
- 6.7.3: Applicable goal resolution and difficulty-aware analytics.
- 6.7.4: Goal profile interface, saving and independent version history.
- 6.7.5.1: Difficulty-aware Mock History integration.
- 6.7.5.2: Difficulty-aware Mock Details integration.
- 6.7.5.3: Difficulty-aware two-mock comparison.
- 6.7.6: Final integration, acceptance, documentation and Graphify.

The original Stage 6 baseline contained 451 passing automated tests.

Retain regression coverage for all behaviour not superseded
by this amendment.

### 17.10 Implementation and acceptance record

Graphify was regenerated and verified on 31 December 2026.

The updated graph contains 925 nodes, 2908 edges and
37 communities, including all 568 automated test methods.

Offline visualization and navigation have been verified.

Stage 7 shall begin after the final Git checkpoint.

#### Database implementation

- SQLite schema version 2.
- Three application tables remain: institutes, mock_tests and goals.
- Goal profiles are distinguished using goals.goal_scope.
- Existing version-1 goal records migrate to General.
- Current goals are resolved independently by pattern and profile.
- Previous goal versions remain immutable through the application.
- Migration creates a verified recovery backup before modifying
  existing database records.
- Original mock marks, identities and timestamps are preserved.

#### Analytics implementation

The following difficulty-aware calculations are implemented
in analytics.py:

- Applicable goal resolution.
- Individual mock goal evaluation.
- Combined overall goal analysis.
- Combined section goal analysis.
- Difficulty-aware two-mock comparison.

Combined raw analysis continues to include all compatible
mock results, regardless of institute or difficulty.

Goal-dependent calculations use the relevant eligible records
and applicable current personal targets.

Undefined targets and explicit zero targets remain distinct.
Positive-target ratios and hit rates exclude zero targets.

Goal attainment is a measure of progress against personal
targets, not an examination normalization or ability estimate.

#### User interface implementation

The following application workflows are implemented:

- General, Easy, Medium and Hard goal selection.
- Independent goal editing and version histories.
- General fallback when a specific goal is absent.
- Difficulty-aware Mock History.
- Difficulty-aware Mock Details.
- Overall and section-wise comparisons between any two mocks.
- Persistent themes and existing keyboard navigation.
- Fully offline operation.

#### Automated verification

| Test category | Result |
|---|---|
| Migration tests | 9 passed |
| Complete database tests | 66 passed |
| Analytics tests | 173 passed |
| Complete regression suite | 568 passed |
| Dependency verification | No broken requirements |

Migration tests are included in the complete database test
count and must not be counted separately in the overall total.

#### Final browser acceptance

All nine end-to-end acceptance scenarios passed:

1. Fresh application with missing goals.
2. General fallback.
3. Difficulty-specific targets.
4. Independent General goal updates.
5. Explicit zero targets overriding fallback.
6. Restoring and configuring difficulty-specific targets.
7. Changing a mock difficulty without changing its raw marks.
8. Independent, immutable goal version histories.
9. Persistence, themes, responsive layout and offline operation.

Final isolated database verification:

- Schema version: 2.
- SQLite integrity: OK.
- Foreign key violations: 0.
- Mock records: 3.
- Goal versions: 7.
- Institute records: 3, including one accidentally created
  and unused test institute.

Two manual fixture-entry discrepancies were identified and
confirmed by the developer. Neither represented an application
defect.

Production database, production settings and the previous
test fixture remained unchanged, as verified by SHA-256
comparisons.

#### Stage 7 integration requirements

The Dashboard shall consume the existing validated analytics
functions rather than reimplementing mathematical calculations
inside Flask routes, HTML templates or JavaScript.

It shall distinguish:

- Combined raw performance across all compatible mocks.
- The General preparation reference goal.
- Difficulty-aware goal evaluation using each mock's applicable
  current target.
- Eligible sample counts and unavailable metrics.
- Overall improvement requirements and combined section deficits.

Stage 8 shall apply the same principles to detailed analytics.

No further application dependencies or database schema changes
are required specifically for the goal-profile amendment.

Graphify regeneration and the final Git checkpoint shall be
completed before Stage 7 begins.

---

## 18. Implementation progress and acceptance

### 18.1 Development status

| Stage | Description | Status |
|---|---|---|
| 1 | Project initialization | Completed |
| 2 | SQLite database foundation | Completed |
| 3 | Knowledge base integration | Completed |
| 4 | Research-based analytics engine | Completed |
| 5 | Responsive interface and themes | Completed |
| 6 | Mock and goal management | Completed |
| 6.7 | Difficulty-specific goal profiles | Completed |
| 7 | Combined performance dashboard | Completed |
| 8 | Consolidated Analytics interface | Completed |
| 9 | Backup, restoration, settings and safe shutdown | Functionally accepted |
| 10 | Windows launcher and packaging | Pending |
| 11 | Final acceptance and delivery | Pending |

### 18.2 Stage 7 acceptance

The Dashboard implementation provides:

- Combined performance across all compatible mocks.
- Current and historical performance summaries.
- Difficulty-aware goal evaluation.
- Raw score and moving-average charts.
- Applicable target markers and General reference goals.
- Section performance, deficits and improvement priorities.
- Consistency statistics and difficulty composition.
- Deterministic insights.
- Empty and insufficient-data states.

All 610 automated tests passed.

### 18.3 Stage 8 acceptance and scope revision

The developer approved a simplified Analytics interface
to avoid unnecessary interface complexity.

Implemented:

- Shared Analytics filters.
- Overall descriptive statistics.
- Score trends and moving averages.
- Difficulty-aware goal progress.
- Goal coverage, signed gaps and attainment.

Intentionally skipped:

- Stage 8.4.
- Stage 8.5.
- Stage 8.6.
- Stage 8.7.

Separate section, difficulty, difficulty-matched and institute
analytics interfaces are not required for V1.

Existing analytical backend functions remain preserved.

All 640 automated tests passed.

### 18.4 Stage 9 functional acceptance

Stage 9.8 completed on 2 January 2027.

Final regression baseline: 763 passing automated tests.

Verified functionality:

- Manual backups.
- Automatic changed-data backups.
- Seven-backup automatic retention.
- Read-only restore previews.
- Exact independent goal profile comparison.
- Corrupt and incompatible backup rejection.
- Explicit restore confirmation.
- Stale restoration protection.
- Mandatory verified recovery backups.
- Guarded restoration and recovery.
- Persistent settings.
- Local server request protection.
- Safe shutdown and restart.
- Fully offline operation.
- Responsive and keyboard-accessible interfaces.

Final isolated database verification:

| Verification | Result |
|---|---|
| Schema version | 2 |
| SQLite integrity | OK |
| Foreign key violations | 0 |
| Institute records | 2 |
| Mock records | 2 |
| Goal versions | 5 |
| Exact State B restoration | PASS |
| State A recovery snapshot | PASS |
| State B recovery snapshot | PASS |
| Original backup preservation | PASS |
| Legitimate backup validation | PASS |
| Automatic retention | PASS |
| No incomplete backups | PASS |
| Production and previous data protection | PASS |

The initial final database verification identified that the
temporary database was still in State A.

The developer subsequently completed restoration from the
verified State B recovery snapshot.

Final verification confirmed exact State B restoration and
the preservation of both recovery snapshots.

No production data was modified.

### 18.5 Current technical baseline

- Application version: 0.1.0.
- Database schema version: 2.
- Application tables: institutes, mock_tests and goals.
- Automated tests: 763 passing.
- Goal profiles: General, Easy, Medium and Hard.
- Themes: Light, Dark, High Contrast Light and High Contrast Dark.
- Runtime server: Waitress.
- Storage: SQLite.
- Runtime operation: Completely offline.
- Distribution target: Standalone Windows application.

### 18.6 Remaining work

- Complete Stage 9 documentation and Graphify checkpoint.
- Complete Stage 9 Git commit and push.
- Implement the Windows launcher.
- Implement packaging and installer configuration.
- Verify clean-machine installation.
- Verify update, reinstall and uninstall behavior.
- Complete final application acceptance.
- Deliver the standalone Windows installer.

The application must not be described as a completed
standalone Windows product until Stages 10 and 11 pass
their mandatory acceptance requirements.