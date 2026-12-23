# Graph Report - mba_cet_tracker  (2026-12-23)

## Corpus Check
- 18 files · ~38,039 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 3 file(s) not represented in the graph (top: (none) 1, .csv 1, .zip 1)

## Summary
- 347 nodes · 1162 edges · 11 communities (4 shown, 7 thin omitted)
- Extraction: 100% EXTRACTED · 0% INFERRED · 0% AMBIGUOUS · INFERRED: 4 edges (avg confidence: 0.92)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `1f5fc853`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- TestRoutes
- TestAnalytics
- prepare_mocks
- TestDatabase
- load_knowledge
- database.py

## God Nodes (most connected - your core abstractions)
1. `TestAnalytics` - 137 edges
2. `TestDatabase` - 59 edges
3. `connect_db()` - 54 edges
4. `load_knowledge()` - 48 edges
5. `TestKnowledge` - 38 edges
6. `get_or_create_institute()` - 33 edges
7. `prepare_mocks()` - 26 edges
8. `KnowledgeValidationError` - 18 edges
9. `list_institutes()` - 17 edges
10. `list_mocks()` - 16 edges

## Surprising Connections (you probably didn't know these)
- `TestRoutes` --uses--> `KnowledgeValidationError`  [INFERRED]
  tests/test_routes.py → knowledge.py
- `TestDatabase` --uses--> `DuplicateMockError`  [INFERRED]
  tests/test_database.py → database.py
- `TestKnowledge` --uses--> `KnowledgeValidationError`  [INFERRED]
  tests/test_knowledge.py → knowledge.py
- `create_app()` --calls--> `init_db()`  [EXTRACTED]
  app.py → database.py
- `create_app()` --calls--> `get_active_pattern()`  [EXTRACTED]
  app.py → knowledge.py

## Import Cycles
- None detected.

## Communities (11 total, 7 thin omitted)

### Community 2 - "prepare_mocks"
Cohesion: 0.11
Nodes (20): adjacent_block_change(), _block_summary(), _date_range(), _difficulty_groups(), difficulty_summary(), generate_insights(), add(), goal_summary() (+12 more)

### Community 3 - "TestDatabase"
Cohesion: 0.13
Nodes (10): connect_db(), delete_mock(), get_current_goals(), get_mock(), get_or_create_institute(), _goal_history_query(), list_goal_versions(), list_institutes() (+2 more)

### Community 4 - "load_knowledge"
Cohesion: 0.11
Nodes (15): _freeze(), get_active_pattern(), get_analysis_defaults(), _get_record(), get_section_strategies(), KnowledgeValidationError, load_knowledge(), _parse_iso_date() (+7 more)

### Community 5 - "database.py"
Cohesion: 0.12
Nodes (13): _build_schema(), _check_duplicate_mock(), create_mock(), DuplicateMockError, init_db(), _mock_identity(), normalize_institute_name(), save_goals() (+5 more)

## Knowledge Gaps
- **7 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `TestAnalytics` connect `TestAnalytics` to `prepare_mocks`, `load_knowledge`, `.worked_fixture`, `.difficulty`, `.make_matched_fixture`, `.insights`, `.moving`?**
  _High betweenness centrality (0.518) - this node is a cross-community bridge._
- **Should `TestAnalytics` be split into smaller, more focused modules?**
  _Cohesion score 0.10631229235880399 - nodes in this community are weakly interconnected._
- **Why does `connect_db()` connect `TestDatabase` to `TestRoutes`, `database.py`?**
  _High betweenness centrality (0.193) - this node is a cross-community bridge._
- **Should `prepare_mocks` be split into smaller, more focused modules?**
  _Cohesion score 0.10685249709639953 - nodes in this community are weakly interconnected._
- **Why does `load_knowledge()` connect `load_knowledge` to `TestRoutes`, `prepare_mocks`, `database.py`?**
  _High betweenness centrality (0.191) - this node is a cross-community bridge._
- **Should `TestDatabase` be split into smaller, more focused modules?**
  _Cohesion score 0.13081650570676032 - nodes in this community are weakly interconnected._
- **Should `load_knowledge` be split into smaller, more focused modules?**
  _Cohesion score 0.11245791245791245 - nodes in this community are weakly interconnected._