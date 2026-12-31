# MBA CET Mock Test Tracker

- **Application version:** 0.1.0
- **Development stage:** Stage 8 — Functional acceptance completed
- **Target examination:** MAH MBA/MMS CET 2027
- **Platform:** Windows
- **Application type:** Offline, single-user application

## 1. Project overview

MBA CET Mock Test Tracker is a personal application designed
to track mock test performance, manage section-wise score
targets and analyze preparation progress across different
institutes and difficulty levels.

The application operates locally without cloud hosting,
external APIs or an internet connection during runtime.

Users manually enter results from mock examinations taken
on external platforms. The application does not host mock
tests, question papers or courses.

## 2. Technology stack

| Technology | Purpose |
|---|---|
| Python 3.14.6 | Backend development |
| Flask 3.1.3 | Web application framework |
| Waitress 3.0.2 | Local WSGI server |
| Jinja2 3.1.6 | HTML templating |
| SQLite / sqlite3 | Local database |
| HTML5 | Page structure |
| CSS3 | Responsive styling and themes |
| Vanilla JavaScript | Interface interactions |
| Chart.js 4.6.3 | Offline chart rendering |
| unittest | Automated testing |
| Git | Version control |
| Graphify | Architecture visualization |

## 3. Supported examination format

The application supports the approved MAH MBA/MMS CET
2027 examination pattern.

| Section | Maximum marks |
|---|---:|
| Logical Reasoning | 60 |
| Abstract Reasoning | 10 |
| Quantitative Aptitude | 40 |
| Verbal Ability and Reading Comprehension | 40 |
| Total | 150 |

Examination configuration is loaded from the validated
local research knowledge base.

Original mock marks are never adjusted automatically.

## 4. Implemented functionality

### Mock management

- Manual mock result entry.
- Institute creation and reuse.
- Unicode-aware institute name normalization.
- Strict section-wise marks validation.
- Live total and percentage calculation.
- Probable duplicate detection and explicit confirmation.
- Searchable and filterable mock history.
- Date range and recent mock filters.
- Score and chronological sorting.
- Individual mock details.
- Mock editing and confirmed deletion.
- Two-mock comparison.
- Preservation of original record identities and creation
  timestamps during edits.

### Goal profile management

The application supports four independent goal profiles:

- General
- Easy
- Medium
- Hard

Each profile contains four manually configured section targets.

The overall target is calculated as the sum of the four
section targets.

Each saved goal creates a new immutable version associated
with the selected profile.

The Goals page displays current targets, relevant recent
performance, goal gaps and independent version histories.

Historical versions are read-only.

### Applicable goal resolution

For every mock result:

1. Identify its recorded difficulty.
2. Use the current goal configured for that difficulty.
3. Use General fallback if the specific profile is absent.
4. Display unavailable goal metrics if neither goal exists.

An explicitly configured zero target does not trigger fallback.

The interface identifies the applicable profile and General
fallback when used.

General remains a separate combined preparation reference.

### Difficulty-aware mock comparison

Any two compatible mock results can be compared regardless
of institute or difficulty.

The comparison displays:

- Original raw marks and percentages.
- Applicable goal profiles.
- Overall and section-wise targets.
- Signed goal gaps.
- Goal attainment percentages.
- Raw marks and percentage-point changes.
- Goal gap and attainment changes.

Goal attainment is calculated against personal targets.
It is not a statistically normalized examination score.

### Combined performance Dashboard

The Dashboard provides a live preparation overview across all
compatible mock results, institutes and difficulty levels.

Implemented features:

- Current performance using the latest five available mocks.
- Best score, total mock count and latest score.
- General reference target.
- Difficulty-aware applicable goal evaluation.
- Overall attainment and improvement requirements.
- Goal coverage and eligible sample counts.
- Chronological raw score trend.
- Trailing five-mock moving average.
- Current applicable goal markers.
- General reference goal line.
- Difficulty-specific chart markers.
- Accessible chart data tables.
- Normalized section performance bars.
- Section-wise goal deficits and improvement priorities.
- Overall and section-wise consistency.
- Non-overlapping previous-five versus latest-five comparison.
- Difficulty composition summaries.
- Deterministic research-informed insights.
- Explicit empty, provisional and unavailable states.

The Dashboard responds to mock creation, editing, deletion and
current goal changes without storing derived analytical values.

All original mock scores remain unchanged by analytical
calculations.

## 5. Database implementation

The application uses Python's built-in sqlite3 module with
SQLite schema version 2.

Exactly three application tables are maintained:

- institutes
- mock_tests
- goals

The goals table includes a goal_scope field supporting
General, Easy, Medium and Hard.

### Implemented database features

- Safe initialization and schema validation.
- Foreign key enforcement.
- Institute creation, normalization and retrieval.
- Complete mock test CRUD operations.
- Examination pattern and marks validation.
- Chronological result ordering.
- Independent current goal retrieval by profile.
- Immutable goal version history through the application.
- Transaction management and rollback.
- Database corruption and write-lock handling.
- Safe migration from schema version 1 to version 2.
- Verified pre-migration recovery backup.

Existing version-1 goal records migrate to General.

Migration preserves existing mock records, institute records,
goal records, primary keys, marks and stored timestamps.

Unsupported or invalid database schemas are rejected safely.

General-purpose backup, restore and retention management
remain scheduled for Stage 9.

## 6. Research knowledge base

The application preserves 14 original research files:

- Nine structured JSON files.
- Four Markdown research documents.
- One historical CSV file.

The nine JSON datasets contain 128 research records.

### Implemented knowledge features

- UTF-8 JSON loading.
- Schema version and research cutoff validation.
- Required record metadata validation.
- Duplicate record ID detection.
- Source reference validation.
- Immutable knowledge snapshots.
- Strict examination pattern validation.
- Analytical configuration validation.
- Section-specific preparation strategies.
- Flask and SQLite startup integration.

The knowledge base is validated before the database is
initialized.

Invalid research configurations prevent application startup.

Historical examination data is reference-only.

The original research files remain independent of user
performance records and personal goal targets.

## 7. Analysis engine

The deterministic, research-informed analytics engine is
implemented in analytics.py.

### Implemented raw performance analysis

- Chronologically ordered mock preparation.
- Combined analysis across institutes and difficulties.
- Overall, recent and historical score statistics.
- Section-wise performance.
- Moving averages.
- Sample standard deviation.
- Non-overlapping five-mock period comparisons.
- Difficulty distributions and descriptive summaries.
- Difficulty-matched period comparisons.
- Institute-wise descriptive summaries.
- Rule-based preparation insights.

### Implemented goal-dependent analysis

- Applicable goal resolution.
- Individual mock goal evaluation.
- Combined overall goal analysis.
- Combined section goal analysis.
- Signed goal gaps.
- Overall improvement requirements.
- Combined section deficits.
- Goal hit counts and rates.
- Difficulty-aware two-mock comparisons.

### Analytical safeguards

- Raw performance metrics use original recorded marks.
- All compatible mock results contribute to combined analysis.
- Recent analysis uses the latest five mocks in the relevant
  selection.
- Small-sample results are identified as provisional.
- Missing goals and explicit zero targets remain distinct.
- Positive-target ratios and hit rates exclude zero targets.
- Goal attainment may exceed 100%.
- Zero-target attainment is unavailable.
- Matched comparisons require two blocks of twelve mocks,
  at least two shared difficulty categories, at least three
  observations per shared category in each block and at
  least 75% coverage in both blocks.
- Exact rational arithmetic is used internally for matched
  calculations.
- Institute averages are descriptive and do not rank
  institute quality.

The application does not generate difficulty bonuses,
artificial adjusted marks, unsupported percentile predictions,
readiness scores or topic-level diagnoses.

## 8. User interface and themes

The application provides a responsive offline interface
using Flask, Jinja2, HTML, CSS and vanilla JavaScript.

The six navigation pages are:

1. Dashboard
2. Add Mock
3. Mock History
4. Analytics
5. Goals
6. Settings

### Implemented shared interface features

- Persistent left sidebar.
- Compact sidebar for narrow windows.
- Active page highlighting.
- Keyboard navigation and focus restoration.
- Global theme selection from every application page.
- Immediate theme switching.
- Persistent theme preferences.
- Centralized CSS theme variables.
- Responsive forms and tables.

### Available themes

- Default (Light)
- Dark
- High Contrast Light
- High Contrast Dark

Theme definitions are maintained independently inside
static/css/themes/.

The theme manager validates and persists the selected theme
using the local settings.json file.

## 9. Chart infrastructure

The application includes a locally bundled Chart.js 4.6.3
distribution and its required license notices.

The reusable chart infrastructure supports:

- Numerical line and bar charts.
- Shared theme-aware rendering.
- Theme-aware axes, legends, grid lines and tooltips.
- Responsive chart sizing.
- Safe chart replacement.
- Empty dataset handling.
- Preservation of original analytical values.
- SHA-256 verification of bundled vendor assets.

All mathematical calculations remain the responsibility
of analytics.py.

JavaScript is used for interface interactions and visualization,
not authoritative analytical calculations.

The chart preview fixture is available at:

    tests/fixtures/chart_preview.html

Production Dashboard chart integration is complete.

The Dashboard uses locally bundled Chart.js, theme-aware
rendering, chronological score data, moving averages and
applicable current goal markers.

Detailed Analytics chart integration is scheduled for Stage 8.

## 10. Development setup

Open PowerShell inside the project directory.

Create a virtual environment:

```powershell
py -m venv .venv
```

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
py -m pip install -r requirements.txt
```

Verify dependencies:

```powershell
py -m pip check
```

Initial dependency installation may require internet access.

Application runtime does not require internet access.

## 11. Running the application

```powershell
py app.py
```

Open:

http://127.0.0.1:8765

Stop the application using Ctrl+C in the terminal.

The server binds exclusively to the local loopback interface.

## 12. Automated testing

Run the complete test suite:

```powershell
py -m unittest discover -s tests -v
```

### Stage 6.7 acceptance baseline

| Verification | Result |
|---|---|
| Migration tests | 9 passed |
| Complete database tests | 66 passed |
| Analytics tests | 173 passed |
| Complete regression suite | 568 passed |
| Dependency verification | No broken requirements |

Migration tests form part of the complete database suite.

All database tests use isolated temporary databases.
Analytics tests use synthetic fixtures based on the supplied
research and approved goal-profile requirements.

### Manual acceptance

All nine final end-to-end browser verification scenarios
passed on 30 December 2026.

Verified behaviour includes:

- Missing goals and General fallback.
- Independent difficulty-specific targets.
- Zero-target handling.
- Cross-difficulty comparisons.
- Mock difficulty editing.
- Immutable goal history.
- Restart persistence.
- Four themes and responsive layouts.
- Complete offline operation.

Final database integrity and foreign key checks passed.

Production data, settings and previous test fixtures remained
unchanged during acceptance testing.

### Stage 7 acceptance baseline

| Verification | Result |
|---|---|
| Database tests | 66 passed |
| Analytics tests | 173 passed |
| Dashboard tests | 42 passed |
| Complete regression suite | 610 passed |
| Dependency verification | No broken requirements |

Dashboard tests form part of the complete regression suite.

### Stage 7 manual acceptance

The Dashboard was verified against controlled temporary
SQLite fixtures.

Verification covered:

- Empty application states.
- Combined performance calculations.
- Difficulty-aware goal applicability.
- General fallback.
- Explicit zero targets.
- Moving averages and chart accuracy.
- Section performance and improvement priorities.
- Sample standard deviations.
- Five-mock and ten-mock eligibility gates.
- Difficulty composition.
- Deterministic insights.
- Recalculation after mock and goal changes.
- Persistent settings.
- All four themes.
- Responsive layouts and keyboard navigation.
- Offline operation.

Final database integrity and foreign key verification passed.

Production databases, settings and previous accepted test
databases remained unchanged.

### Analytics

The application provides a consolidated Analytics view with:

- Institute, difficulty, date-range and recent-count filters.
- Overall performance statistics and recent consistency.
- Interactive raw-score and moving-average charts.
- Difficulty-specific goal evaluation and General fallback.
- Achievement rates, goal gaps, improvement requirements and coverage.
- Accessible chart data tables.

The Analytics interface intentionally uses one consolidated view
to avoid duplicating Dashboard functionality.

### Stage 8 acceptance baseline

| Verification | Result |
|---|---|
| Database tests | 66 passed |
| Mathematical analytics tests | 173 passed |
| Dashboard route tests | 42 passed |
| Analytics route tests | 30 passed |
| Full regression suite | 640 passed |
| Database integrity | PASS |
| Protected production files | Unchanged |

Focused test categories are included in the complete regression suite.

Stages 8.4–8.7 were intentionally skipped following an approved
scope revision. Existing analytical engine functions remain
available for future development.

## 13. Project structure

```text
mba_cet_tracker/
├── app.py
├── database.py
├── analytics.py
├── knowledge.py
├── theme_manager.py
├── requirements.txt
├── README.md
├── Plan.md
├── .gitignore
├── .gitattributes
├── knowledge_base/
├── templates/
│   ├── base.html
│   ├── dashboard.html
│   ├── goals.html
│   ├── history.html
│   ├── mock_form.html
│   ├── mock_detail.html
│   ├── mock_comparison.html
│   ├── placeholder.html
│   └── settings.html
├── static/
│   ├── css/
│   │   ├── style.css
│   │   ├── themes.css
│   │   └── themes/
│   ├── js/
│   └── vendor/
├── tests/
│   └── fixtures/
├── docs/
│   └── research/
├── graphify-out/
├── data/
├── backups/
└── packaging/
```

Personal databases, backups, settings and virtual
environments must not be committed to version control.

## 14. Architecture visualization

Open:

    graphify-out/graph.html

Graphify documents module relationships, application data
flow, analytics, database operations, frontend dependencies
and automated test coverage.

The graph visualization must operate offline using locally
bundled visualization assets.

Keep graph.html and its required vendor assets together.

The Stage 7 architecture graph documents the integrated
Dashboard, difficulty-aware analytical functions, local chart
rendering, templates and automated test relationships.

Graph statistics are recorded in GRAPH_REPORT.md.

Generated graph statistics are recorded in GRAPH_REPORT.md.
Do not reuse outdated node or edge counts.

## 15. Development roadmap

| Stage | Description | Status |
|---|---|---|
| 1 | Project initialization | Complete |
| 2 | Database foundation | Complete |
| 3 | Knowledge base integration | Complete |
| 4 | Mathematical analysis engine | Complete |
| 5 | Shared frontend and themes | Complete |
| 6 | Mock and goal management | Complete |
| 6.7 | Difficulty-specific goal extension | Complete |
| 7 | Dashboard | Functional acceptance complete |
| 8 | Detailed analytics | Next |
| 9 | Data protection and settings | Pending |
| 10 | Windows launcher and packaging | Pending |
| 11 | Final acceptance and delivery | Pending |

The Stage 7 documentation, Graphify update and Git checkpoint
must be finalized before Stage 8 begins.

The current graph contains 925 nodes, 2908 edges and
37 communities, representing all 568 automated test methods.

Offline visualization, search and navigation have been
manually verified.

## 16. Current limitations

- The detailed Analytics page is not implemented.
- General-purpose backup and restore management is pending.
- Windows launcher and installer packaging are pending.
- Personal goal attainment is not statistically calibrated
  examination performance.
- No personal mock results or default goals are seeded.

## 17. Development principles

- Minimum necessary complexity.
- Test-driven development.
- Offline-first architecture.
- Evidence-based mathematics.
- Preservation of original mock scores.
- Explicit handling of unavailable data.
- No unsupported difficulty adjustments.
- Explicit developer approval before architectural changes.
- Graphify updates after major development stages.

Plan.md is the authoritative project specification.

The approved difficulty-specific goal amendment in Section 17
takes precedence over conflicting original goal requirements.