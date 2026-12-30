# Graph Report - mba_cet_tracker  (2026-12-30)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 925 nodes · 2908 edges · 37 communities (8 shown, 29 thin omitted)
- Extraction: 99% EXTRACTED · 1% INFERRED · 0% AMBIGUOUS · INFERRED: 27 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `82a91b63`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- TestRoutes
- TestAnalytics
- analytics.py
- TestDatabase
- load_knowledge
- database.py
- .seed_history_mock
- .mock_post_data
- .seed_history_goal
- .goals_post_data
- .make_mock
- HistoryComparisonParser
- HistoryParser
- ThemeManager
- Chart.js v4.6.3 (local bundle)
- base.html

## God Nodes (most connected - your core abstractions)
1. `TestRoutes` - 309 edges
2. `TestAnalytics` - 198 edges
3. `connect_db()` - 120 edges
4. `TestDatabase` - 80 edges
5. `create_app()` - 53 edges
6. `load_knowledge()` - 48 edges
7. `get_or_create_institute()` - 42 edges
8. `list_mocks()` - 42 edges
9. `TestKnowledge` - 38 edges
10. `prepare_mocks()` - 35 edges

## Surprising Connections (you probably didn't know these)
- `TestRoutes` --uses--> `KnowledgeValidationError`  [INFERRED]
  tests/test_routes.py → knowledge.py
- `TestDatabase` --uses--> `DuplicateMockError`  [INFERRED]
  tests/test_database.py → database.py
- `TestThemeManager` --uses--> `ThemeManager`  [INFERRED]
  tests/test_theme_manager.py → theme_manager.py
- `TestThemes` --uses--> `ThemeManager`  [INFERRED]
  tests/test_themes.py → theme_manager.py
- `TestKnowledge` --uses--> `KnowledgeValidationError`  [INFERRED]
  tests/test_knowledge.py → knowledge.py

## Import Cycles
- None detected.

## Communities (37 total, 29 thin omitted)

### Community 2 - "analytics.py"
Cohesion: 0.09
Nodes (30): adjacent_block_change(), _block_summary(), combined_goal_summary(), combined_section_summary(), _compare_goal_metrics(), compare_mocks_with_profiles(), _date_range(), _difficulty_groups() (+22 more)

### Community 3 - "TestDatabase"
Cohesion: 0.07
Nodes (27): create_app(), add_mock(), duplicate_fingerprint(), edit_mock(), get_csrf_token(), goals_page(), mock_detail(), parse_comparison_ids() (+19 more)

### Community 4 - "load_knowledge"
Cohesion: 0.10
Nodes (15): _freeze(), get_active_pattern(), get_analysis_defaults(), _get_record(), get_section_strategies(), KnowledgeValidationError, load_knowledge(), _parse_iso_date() (+7 more)

### Community 5 - "database.py"
Cohesion: 0.09
Nodes (20): _build_schema(), _check_duplicate_mock(), _create_migration_backup(), DuplicateMockError, init_db(), _mock_identity(), normalize_institute_name(), save_goals() (+12 more)

### Community 10 - ".seed_history_mock"
Cohesion: 0.06
Nodes (3): EditFormParser, MockDetailParser, update_then_fail()

### Community 14 - ".mock_post_data"
Cohesion: 0.07
Nodes (4): DeleteDialogParser, GoalHistoryParser, LayoutParser, MockFormParser

### Community 30 - "ThemeManager"
Cohesion: 0.07
Nodes (5): TestThemeManager, read_tokens(), resolve(), TestThemes, ThemeManager

### Community 61 - "base.html"
Cohesion: 0.09
Nodes (11): analytics_page(), dashboard(), createChart(), getPalette(), themeAxis(), closeNarrowSidebar(), isExpanded(), readSession() (+3 more)

## Knowledge Gaps
- **1 isolated node(s):** `Chart.js v4.6.3 (local bundle)`
  These have ≤1 connection - possible missing edges. (Counts symbols only; 121 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **29 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `TestRoutes` connect `TestRoutes` to `TestDatabase`, `load_knowledge`, `database.py`, `.seed_history_mock`, `.seed_goal_profile`, `.parse_history_filters`, `.mock_post_data`, `.seed_history_goal`, `.goals_post_data`, `HistoryComparisonParser`, `HistoryParser`, `.parse_settings_ui`, `.prepare_edit_duplicate_warning`, `.parse_page`, `.post_theme`?**
  _High betweenness centrality (0.330) - this node is a cross-community bridge._
- **What connects `Chart.js v4.6.3 (local bundle)` to the rest of the system?**
  _1 weakly-connected nodes found - possible missing edges._
- **Should `TestRoutes` be split into smaller, more focused modules?**
  _Cohesion score 0.09116809116809117 - nodes in this community are weakly interconnected._
- **Why does `TestAnalytics` connect `TestAnalytics` to `analytics.py`, `load_knowledge`, `.worked_fixture`, `.adjacent_fixture`, `.make_matched_fixture`, `.insights`, `.combined_goal_fixture`, `.make_mock`, `.summarize`?**
  _High betweenness centrality (0.263) - this node is a cross-community bridge._
- **Should `TestAnalytics` be split into smaller, more focused modules?**
  _Cohesion score 0.08139534883720931 - nodes in this community are weakly interconnected._
- **Why does `connect_db()` connect `TestDatabase` to `TestRoutes`, `analytics.py`, `database.py`, `.seed_history_mock`, `.seed_goal_profile`, `.parse_history_filters`, `.mock_post_data`, `.seed_history_goal`, `.goals_post_data`, `HistoryParser`, `.parse_settings_ui`, `.prepare_edit_duplicate_warning`?**
  _High betweenness centrality (0.141) - this node is a cross-community bridge._
- **Should `analytics.py` be split into smaller, more focused modules?**
  _Cohesion score 0.08636363636363636 - nodes in this community are weakly interconnected._