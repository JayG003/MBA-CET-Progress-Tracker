# MBA CET Mock Test Tracker

**Version:** 0.1.0
**Development stage:** Stage 2 — SQLite Database Foundation
**Target examination:** MAH MBA/MMS CET 2027
**Platform:** Windows
**Application type:** Offline, single-user application

## 1. Project overview

MBA CET Mock Test Tracker is a personal application designed to track mock test performance, manage section-wise score targets and analyze preparation progress across different institutes and difficulty levels.

The application operates locally without requiring cloud hosting, external APIs or an internet connection during runtime.

## 2. Technology stack

| Technology | Purpose |
|---|---|
| Python 3.14.6 | Backend development |
| Flask 3.1.3 | Web application framework |
| Waitress 3.0.2 | Local WSGI server |
| Jinja2 3.1.6 | HTML templating |
| HTML5 | Page structure |
| CSS3 | Interface styling |
| unittest | Automated testing |
| Git | Version control |
| Graphify | Architecture visualization |
| SQLite | Planned database |

## 3. Current functionality

- Local Flask application.
- Application factory architecture.
- Waitress server configuration.
- Minimal startup page.
- Jinja2 template inheritance.
- Locally served CSS.
- Automated route tests.
- Preserved research knowledge base.
- Graphify dependency visualization.

## Analysis engine

The application includes a deterministic, research-informed
analytics engine implemented in `analytics.py`.

### Implemented analytics

- Validated, chronologically ordered mock preparation.
- Equal-weight combined analysis across all institutes
  and difficulty levels.
- Overall, recent and historical score statistics.
- Section-wise performance and goal attainment.
- Overall improvement requirements and combined section deficits.
- Goal hit counts and rates.
- Moving averages and sample standard deviation.
- Non-overlapping five-mock period comparisons.
- Difficulty distributions and descriptive summaries.
- Difficulty-matched comparisons using pooled shared weights.
- Institute-wise descriptive summaries.
- Rule-based insights using the local research knowledge base.

### Analytical safeguards

- Primary metrics always use original recorded marks.
- Recent analysis uses the latest five eligible mocks.
- Small-sample results are identified as provisional.
- Matched comparisons require two blocks of twelve mocks,
  at least two shared difficulty categories, at least three
  observations per shared category in each block, and at
  least 75% coverage in both blocks.
- Exact rational arithmetic is used internally for matched
  calculations to prevent false changes caused by
  floating-point precision.
- Institute averages are descriptive and do not rank
  institute quality.
- Missing data is distinguished from zero marks.
- Original mock records and goal versions remain unchanged.
- No score bonuses, percentile predictions, readiness scores,
  or unsupported topic-level diagnoses are generated.
- No external AI services or internet connectivity are required.

## Database Implementation

The application uses Python's built-in `sqlite3` module with SQLite schema version 1.

### Implemented Database Features

- Safe database initialization and schema validation.
- Foreign key enforcement.
- Unicode-aware institute name normalization.
- Institute creation and retrieval.
- Complete mock test CRUD operations.
- Strict examination pattern and marks validation.
- Probable duplicate detection and confirmation.
- Chronological mock history.
- Current goals and immutable goal version history through the application.
- Transaction management and rollback.
- Database corruption and write-lock handling.

The database contains exactly **three application tables**: `institutes`, `mock_tests`, and `goals`.

## 4. Development setup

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

Initial dependency installation may require internet access. Application runtime does not.

## 5. Running the application

```powershell
py app.py
```

Open the following address in a browser:

http://127.0.0.1:8765

Stop the application using Ctrl+C in the terminal.

The server is configured to bind exclusively to the loopback interface.

## Automated testing

Run the complete test suite:

```powershell
py -m unittest discover -s tests -v
```

| Test category | Passed |
|---|---:|
| Database | 49 |
| Knowledge base | 32 |
| Flask routes | 12 |
| Analytics | 119 |
| Total | 212 |

The analytics tests use synthetic fixtures based on the
supplied research. Database tests use isolated temporary databases.

## 7. Project structure

```text
mba_cet_tracker/
├── app.py
├── requirements.txt
├── README.md
├── Plan.md
├── .gitignore
├── knowledge_base/
├── templates/
│   ├── base.html
│   └── dashboard.html
├── static/
│   ├── css/
│   │   └── style.css
│   ├── js/
│   └── vendor/
├── tests/
│   └── test_routes.py
├── docs/
│   └── research/
├── graphify-out/
├── data/
├── backups/
└── packaging/
```

## 8. Research knowledge base

The project preserves 14 original research files:

- Nine structured JSON files.
- Four Markdown research documents.
- One historical CSV file.

All research files and Plan.md passed SHA-256 comparison against the supplied reference manifest.

The research knowledge base is not yet loaded by the application. Integration is scheduled for Stage 3.

Historical examination data is reference-only. The application will support the approved 2027 examination pattern.

## Knowledge base implementation

The application uses a local, read-only research knowledge base
consisting of nine JSON datasets and 128 research records.

### Implemented knowledge features

- UTF-8 JSON loading.
- Schema version and research cutoff validation.
- Required record metadata validation.
- Duplicate record ID detection.
- Source reference validation.
- Immutable knowledge snapshots.
- Strict 2027 examination pattern validation.
- Approved analytical configuration validation.
- Disabled difficulty bonuses and automatic equating.
- Disabled unsupported percentile predictions.
- Section-specific preparation strategies.
- Flask and SQLite startup integration.
- Safe startup failure handling.

### Application startup

The application validates the knowledge base before initializing
the SQLite database.

Invalid research configurations prevent application startup.
Existing databases are preserved when validation fails.

The application stores the validated knowledge snapshot in
Flask extensions and the database path in Flask configuration.

## 9. Architecture visualization

Open `graphify-out/graph.html` in a browser.

Current Graphify baseline:

- 106 nodes.
- 387 edges.
- 10 communities.
- It includes all 53 automated test methods.
- Local visualization library.

The visualization uses a locally bundled JavaScript library.
Python dependency coverage is available, while frontend, research and individual SQL table relationships remain limited.

Keep the visualization's vendor directory alongside graph.html.

## 10. User interface and theme system

The application provides a responsive, offline user interface
using Flask, Jinja2, HTML, CSS and vanilla JavaScript.

### Implemented features

- Six application navigation pages.
- Persistent left sidebar.
- Compact sidebar for narrow windows.
- Active page highlighting.
- Keyboard navigation and focus restoration.
- Global theme selection from every application page.
- Immediate theme switching.
- Persistent theme preferences.
- Centralized CSS theme variables.
- Responsive layout.

### Available themes

- Default (Light)
- Dark
- High Contrast Light
- High Contrast Dark

Theme definitions are maintained independently inside
`static/css/themes/`.

The theme manager validates and persists the selected theme
using the local settings.json file.

## Chart rendering infrastructure

The application includes a locally bundled Chart.js 4.6.3
distribution with its required MIT license notices.

### Implemented features

- Shared theme-aware chart rendering helper.
- Numerical line and bar charts.
- Theme-aware axes, legends, grid lines and tooltips.
- Responsive chart sizing.
- Safe chart replacement.
- Empty dataset handling.
- Preservation of original analytical values.
- SHA-256 verification of bundled vendor assets.

All mathematical calculations remain the responsibility
of analytics.py. JavaScript is used only for visualization.

The chart preview uses synthetic data and is independent
of the application database.

### Browser test fixture

Open the following file directly in a browser:

    tests/fixtures/chart_preview.html

Both chart types have been manually verified across
all four themes.

All 72 browser fixture checks passed.

Responsive sizing, keyboard controls, theme switching,
offline operation and browser console checks also passed.

Production dashboard and analytics charts will be
implemented in their respective development stages.

## 11. Development roadmap

1. Project initialization.
2. Database foundation.
3. Knowledge base integration.
4. Mathematical analysis engine.
5. Shared frontend and four themes.
6. Mock and goal management.
7. Dashboard.
8. Detailed analytics.
9. Data protection and settings.
10. Windows launcher and packaging.
11. Final acceptance and delivery.

### Development status

- Stage 1: Project initialization — Complete
- Stage 2: Database foundation — Complete
- Stage 3: Knowledge base — Implementation and tests complete
- Stage 4: Analysis Engine: implemented and tested.
- Stage 5: Establishes the reusable application interface, theme system, navigation and chart rendering infrastructure.

The analytics engine is currently independent of the frontend.
Dashboard presentation, forms, chart integration, filtering and
theme support will be completed in subsequent development stages.

## 12. Development principles

- Minimum necessary complexity.
- Test-driven development.
- Offline-first architecture.
- Evidence-based calculations.
- Preserve original mock scores.
- No unsupported difficulty adjustments.
- Explicit approval before architectural changes.
- Update Graphify after each major development stage.

Plan.md is the authoritative project specification.

## 13. Current limitations

- Production Flask database integration awaits the validated knowledge loader in Stage 3.
- Full mock management forms and goal management pages are pending.
- Mathematical analysis is scheduled for Stage 4.
- Complete frontend and theme development is pending.
- Backup and restore functionality is scheduled for Stage 9.
- The Graphify vendor license documentation requires completion.

No personal mock results or default goals are seeded.

The application version remains `0.1.0`.