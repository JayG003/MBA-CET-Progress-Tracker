# Graph Report - mba_cet_tracker  (2026-12-20)

## Corpus Check
- 14 files · ~25,667 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 3 file(s) not represented in the graph (top: (none) 1, .csv 1, .zip 1)

## Summary
- 106 nodes · 387 edges · 10 communities (4 shown, 6 thin omitted)
- Extraction: 99% EXTRACTED · 1% INFERRED · 0% AMBIGUOUS · INFERRED: 2 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `eb05a375`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- TestRoutes
- get_or_create_institute
- .goal_data
- TestDatabase
- connect_db
- database.py
- save_goals
- DuplicateMockError
- init_db

## God Nodes (most connected - your core abstractions)
1. `TestDatabase` - 59 edges
2. `connect_db()` - 50 edges
3. `get_or_create_institute()` - 31 edges
4. `list_institutes()` - 14 edges
5. `list_mocks()` - 14 edges
6. `get_mock()` - 13 edges
7. `get_current_goals()` - 10 edges
8. `list_goal_versions()` - 10 edges
9. `init_db()` - 7 edges
10. `update_mock()` - 7 edges

## Surprising Connections (you probably didn't know these)
- `TestDatabase` --uses--> `DuplicateMockError`  [INFERRED]
  tests/test_database.py → database.py

## Import Cycles
- None detected.

## Communities (10 total, 6 thin omitted)

### Community 1 - "get_or_create_institute"
Cohesion: 0.26
Nodes (4): delete_mock(), get_mock(), get_or_create_institute(), list_mocks()

### Community 2 - ".goal_data"
Cohesion: 0.31
Nodes (3): get_current_goals(), _goal_history_query(), list_goal_versions()

### Community 5 - "database.py"
Cohesion: 0.50
Nodes (6): _check_duplicate_mock(), create_mock(), _mock_identity(), normalize_institute_name(), update_mock(), _validate_mock_data()

### Community 7 - "save_goals"
Cohesion: 0.40
Nodes (4): _build_schema(), save_goals(), _validate_pattern(), _validate_scores()

## Knowledge Gaps
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `TestDatabase` connect `TestDatabase` to `get_or_create_institute`, `.goal_data`, `connect_db`, `test_database.py`, `DuplicateMockError`, `init_db`?**
  _High betweenness centrality (0.277) - this node is a cross-community bridge._
- **Why does `connect_db()` connect `connect_db` to `get_or_create_institute`, `.goal_data`, `TestDatabase`, `database.py`, `test_database.py`, `init_db`?**
  _High betweenness centrality (0.175) - this node is a cross-community bridge._