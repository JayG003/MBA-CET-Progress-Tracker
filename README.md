# MBA CET Mock Test Tracker

**Version:** 0.1.0  
**Development stage:** Stage 1 — Project Initialization  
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

Database operations, mock management, goals and analytics have not yet been implemented.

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

## 6. Automated testing

```powershell
py -m unittest discover -s tests -v
```

Current test coverage:

- Application creation.
- Home page rendering.
- Static CSS resource loading.
- Unknown route handling.

Latest result: 4 tests passed, 0 failures.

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

## 9. Architecture visualization

Open `graphify-out/graph.html` in a browser.

Current Graphify baseline:

- 13 nodes.
- 15 edges.
- 3 communities.
- No detected import cycles.
- Local visualization library.

The graph currently represents Python code dependencies. Frontend and research relationships are not fully represented.

Keep the visualization's vendor directory alongside graph.html.

## 10. Development roadmap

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

## 11. Development principles

- Minimum necessary complexity.
- Test-driven development.
- Offline-first architecture.
- Evidence-based calculations.
- Preserve original mock scores.
- No unsupported difficulty adjustments.
- Explicit approval before architectural changes.
- Update Graphify after each major development stage.

Plan.md is the authoritative project specification.

## 12. Current limitations

- No database implementation.
- No mock result entry.
- No goal management.
- No mathematical analysis engine.
- No full dashboard or theme system.
- No standalone Windows installer.
- Graphify coverage is limited to extracted code relationships.

These features will be implemented in their approved development stages.