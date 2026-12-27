# Graph Report - mba_cet_tracker  (2026-12-27)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 487 nodes · 1419 edges · 14 communities (7 shown, 7 thin omitted)
- Extraction: 99% EXTRACTED · 1% INFERRED · 0% AMBIGUOUS · INFERRED: 17 edges (avg confidence: 0.87)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `dbe6d395`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- TestRoutes
- TestAnalytics
- prepare_mocks
- TestDatabase
- load_knowledge
- database.py
- TestThemeManager
- ThemeManager
- base.html

## God Nodes (most connected - your core abstractions)
1. `TestAnalytics` - 137 edges
2. `TestDatabase` - 59 edges
3. `connect_db()` - 54 edges
4. `TestRoutes` - 50 edges
5. `load_knowledge()` - 48 edges
6. `TestKnowledge` - 38 edges
7. `get_or_create_institute()` - 33 edges
8. `prepare_mocks()` - 26 edges
9. `create_app()` - 23 edges
10. `TestThemeManager` - 21 edges

## Surprising Connections (you probably didn't know these)
- `TestRoutes` --uses--> `KnowledgeValidationError`  [INFERRED]
  tests/test_routes.py → knowledge.py
- `TestRoutes` --uses--> `ThemeManager`  [INFERRED]
  tests/test_routes.py → theme_manager.py
- `TestThemeManager` --uses--> `ThemeManager`  [INFERRED]
  tests/test_theme_manager.py → theme_manager.py
- `TestDatabase` --uses--> `DuplicateMockError`  [INFERRED]
  tests/test_database.py → database.py
- `TestThemes` --uses--> `ThemeManager`  [INFERRED]
  tests/test_themes.py → theme_manager.py

## Import Cycles
- None detected.

## Communities (14 total, 7 thin omitted)

### Community 0 - "TestRoutes"
Cohesion: 0.05
Nodes (10): create_app(), add_mock(), analytics_page(), goals_page(), mock_history(), render_settings(), settings_page(), LayoutParser (+2 more)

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
Cohesion: 0.10
Nodes (15): _build_schema(), _check_duplicate_mock(), create_mock(), DuplicateMockError, init_db(), _mock_identity(), normalize_institute_name(), save_goals() (+7 more)

### Community 30 - "ThemeManager"
Cohesion: 0.12
Nodes (4): read_tokens(), resolve(), TestThemes, ThemeManager

### Community 61 - "base.html"
Cohesion: 0.10
Nodes (11): dashboard(), createChart(), getPalette(), themeAxis(), closeNarrowSidebar(), isExpanded(), readSession(), setExpanded() (+3 more)

## Knowledge Gaps
- **7 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `TestAnalytics` connect `TestAnalytics` to `prepare_mocks`, `load_knowledge`, `.worked_fixture`, `.adjacent_fixture`, `.make_matched_fixture`, `.insights`, `.variability`?**
  _High betweenness centrality (0.402) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `TestRoutes` (e.g. with `KnowledgeValidationError` and `ThemeManager`) actually correct?**
  _`TestRoutes` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Should `TestRoutes` be split into smaller, more focused modules?**
  _Cohesion score 0.05034965034965035 - nodes in this community are weakly interconnected._
- **Why does `load_knowledge()` connect `load_knowledge` to `TestRoutes`, `prepare_mocks`, `database.py`?**
  _High betweenness centrality (0.162) - this node is a cross-community bridge._
- **Should `TestAnalytics` be split into smaller, more focused modules?**
  _Cohesion score 0.10241545893719807 - nodes in this community are weakly interconnected._
- **Why does `TestRoutes` connect `TestRoutes` to `TestDatabase`, `load_knowledge`, `database.py`, `ThemeManager`?**
  _High betweenness centrality (0.148) - this node is a cross-community bridge._
- **Should `prepare_mocks` be split into smaller, more focused modules?**
  _Cohesion score 0.10685249709639953 - nodes in this community are weakly interconnected._