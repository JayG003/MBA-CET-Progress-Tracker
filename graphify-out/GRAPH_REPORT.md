# Graph Report - mba_cet_tracker  (2026-12-21)

## Corpus Check
- 16 files · ~28,880 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 3 file(s) not represented in the graph (top: (none) 1, .csv 1, .zip 1)

## Summary
- 171 nodes · 620 edges · 8 communities (5 shown, 3 thin omitted)
- Extraction: 99% EXTRACTED · 1% INFERRED · 0% AMBIGUOUS · INFERRED: 4 edges (avg confidence: 0.92)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `bbee598d`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- TestRoutes
- get_or_create_institute
- .goal_data
- TestDatabase
- load_knowledge
- database.py
- knowledge.py
- get_or_create_institute

## God Nodes (most connected - your core abstractions)
1. `TestDatabase` - 59 edges
2. `connect_db()` - 54 edges
3. `load_knowledge()` - 46 edges
4. `TestKnowledge` - 38 edges
5. `get_or_create_institute()` - 33 edges
6. `KnowledgeValidationError` - 18 edges
7. `list_institutes()` - 17 edges
8. `list_mocks()` - 16 edges
9. `TestRoutes` - 15 edges
10. `get_mock()` - 13 edges

## Surprising Connections (you probably didn't know these)
- `TestKnowledge` --uses--> `KnowledgeValidationError`  [INFERRED]
  tests/test_knowledge.py → knowledge.py
- `TestRoutes` --uses--> `KnowledgeValidationError`  [INFERRED]
  tests/test_routes.py → knowledge.py
- `TestDatabase` --uses--> `DuplicateMockError`  [INFERRED]
  tests/test_database.py → database.py
- `create_app()` --calls--> `init_db()`  [EXTRACTED]
  app.py → database.py
- `create_app()` --calls--> `get_active_pattern()`  [EXTRACTED]
  app.py → knowledge.py

## Import Cycles
- None detected.

## Communities (8 total, 3 thin omitted)

### Community 2 - ".goal_data"
Cohesion: 0.31
Nodes (3): get_current_goals(), _goal_history_query(), list_goal_versions()

### Community 3 - "TestDatabase"
Cohesion: 0.21
Nodes (3): connect_db(), list_institutes(), TestDatabase

### Community 4 - "load_knowledge"
Cohesion: 0.16
Nodes (3): get_active_pattern(), load_knowledge(), TestKnowledge

### Community 5 - "database.py"
Cohesion: 0.13
Nodes (13): _build_schema(), _check_duplicate_mock(), create_mock(), DuplicateMockError, init_db(), _mock_identity(), normalize_institute_name(), save_goals() (+5 more)

### Community 6 - "knowledge.py"
Cohesion: 0.24
Nodes (12): _freeze(), get_analysis_defaults(), _get_record(), get_section_strategies(), KnowledgeValidationError, _parse_iso_date(), _read_json(), _valid_exam_year() (+4 more)

## Knowledge Gaps
- **3 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `load_knowledge()` connect `load_knowledge` to `TestRoutes`, `database.py`, `knowledge.py`?**
  _High betweenness centrality (0.274) - this node is a cross-community bridge._
- **Should `database.py` be split into smaller, more focused modules?**
  _Cohesion score 0.13257575757575757 - nodes in this community are weakly interconnected._
- **Why does `connect_db()` connect `TestDatabase` to `TestRoutes`, `get_or_create_institute`, `.goal_data`, `database.py`, `get_or_create_institute`?**
  _High betweenness centrality (0.203) - this node is a cross-community bridge._
- **Why does `KnowledgeValidationError` connect `knowledge.py` to `TestRoutes`, `load_knowledge`, `database.py`?**
  _High betweenness centrality (0.109) - this node is a cross-community bridge._