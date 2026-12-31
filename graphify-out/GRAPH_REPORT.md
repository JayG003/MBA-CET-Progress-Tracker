# Graph Report - mba_cet_tracker  (2026-12-31)

## Corpus Check
- 35 files · ~88,427 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .csv 1, .zip 1)

## Summary
- 1015 nodes · 3225 edges · 41 communities (8 shown, 33 thin omitted)
- Extraction: 99% EXTRACTED · 1% INFERRED · 0% AMBIGUOUS · INFERRED: 25 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `0de0e4e8`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- TestRoutes
- analytics.py
- TestDatabase
- app.py
- HistoryParser
- .seed_history_mock
- .seed_goal_profile
- .mock_post_data
- .seed_history_goal
- TestAnalytics
- HistoryComparisonParser
- navigation.js
- .prepare_edit_duplicate_warning
- ThemeManager
- charts.js

## God Nodes (most connected - your core abstractions)
1. `TestRoutes` - 391 edges
2. `TestAnalytics` - 198 edges
3. `connect_db()` - 123 edges
4. `TestDatabase` - 80 edges
5. `create_app()` - 60 edges
6. `load_knowledge()` - 48 edges
7. `list_mocks()` - 44 edges
8. `get_or_create_institute()` - 42 edges
9. `TestKnowledge` - 38 edges
10. `prepare_mocks()` - 36 edges

## Surprising Connections (you probably didn't know these)
- `fail_after_insert()` --calls--> `save_goals()`  [EXTRACTED]
  tests/test_routes.py → database.py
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

## Communities (41 total, 33 thin omitted)

### Community 2 - "analytics.py"
Cohesion: 0.05
Nodes (49): adjacent_block_change(), _block_summary(), combined_goal_summary(), combined_section_summary(), _compare_goal_metrics(), compare_mocks_with_profiles(), _date_range(), _difficulty_groups() (+41 more)

### Community 3 - "TestDatabase"
Cohesion: 0.08
Nodes (9): mock_detail(), connect_db(), get_current_goals(), get_mock(), get_or_create_institute(), list_goal_versions(), list_institutes(), list_mocks() (+1 more)

### Community 4 - "app.py"
Cohesion: 0.06
Nodes (37): _build_schema(), _check_duplicate_mock(), _create_migration_backup(), create_mock(), delete_mock(), DuplicateMockError, _goal_history_query(), init_db() (+29 more)

### Community 11 - ".seed_goal_profile"
Cohesion: 0.09
Nodes (3): GoalsFormParser, fail_after_insert(), fail_after_insert()

### Community 14 - ".mock_post_data"
Cohesion: 0.09
Nodes (4): DeleteDialogParser, GoalHistoryParser, LayoutParser, MockFormParser

### Community 19 - "navigation.js"
Cohesion: 0.39
Nodes (5): closeNarrowSidebar(), isExpanded(), readSession(), setExpanded(), syncNavigation()

### Community 30 - "ThemeManager"
Cohesion: 0.07
Nodes (4): TestThemeManager, resolve(), TestThemes, ThemeManager

### Community 61 - "charts.js"
Cohesion: 0.28
Nodes (4): createChart(), getPalette(), themeAxis(), TestChartAssets

## Knowledge Gaps
- **33 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `TestRoutes` connect `TestRoutes` to `.seed_dashboard_context`, `.parse_history_comparison`, `app.py`, `.parse_goals_form`, `HistoryParser`, `TestDatabase`, `.seed_history_mock`, `.seed_goal_profile`, `.parse_history_filters`, `.seed_history_goal`, `.mock_post_data`, `HistoryComparisonParser`, `.parse_settings_ui`, `.parse_mock_form`, `.prepare_edit_duplicate_warning`, `.parse_page`, `.post_theme`?**
  _High betweenness centrality (0.393) - this node is a cross-community bridge._
- **Should `TestRoutes` be split into smaller, more focused modules?**
  _Cohesion score 0.08333333333333333 - nodes in this community are weakly interconnected._
- **Why does `TestAnalytics` connect `TestAnalytics` to `.resolve_profile`, `analytics.py`, `.moving`, `app.py`, `.worked_fixture`, `.adjacent_fixture`, `.make_matched_fixture`, `.insights`, `.combined_goal_fixture`?**
  _High betweenness centrality (0.207) - this node is a cross-community bridge._
- **Should `analytics.py` be split into smaller, more focused modules?**
  _Cohesion score 0.05236091631603553 - nodes in this community are weakly interconnected._
- **Why does `get_active_pattern()` connect `app.py` to `TestRoutes`, `analytics.py`, `TestDatabase`, `.seed_history_mock`, `.seed_history_goal`?**
  _High betweenness centrality (0.132) - this node is a cross-community bridge._
- **Should `TestDatabase` be split into smaller, more focused modules?**
  _Cohesion score 0.08146711338388292 - nodes in this community are weakly interconnected._
- **Should `app.py` be split into smaller, more focused modules?**
  _Cohesion score 0.055036344755970926 - nodes in this community are weakly interconnected._