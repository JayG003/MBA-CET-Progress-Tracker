# Graph Report - mba_cet_tracker  (2026-12-31)

## Corpus Check
- 35 files · ~83,948 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .csv 1, .zip 1)

## Summary
- 978 nodes · 3096 edges · 41 communities (10 shown, 31 thin omitted)
- Extraction: 99% EXTRACTED · 1% INFERRED · 0% AMBIGUOUS · INFERRED: 25 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `ef37e720`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- TestRoutes
- analytics.py
- TestDatabase
- load_knowledge
- database.py
- .seed_history_mock
- .seed_goal_profile
- .mock_post_data
- .seed_history_goal
- .assert_goal_integration
- TestAnalytics
- HistoryComparisonParser
- create_app
- test_knowledge.py
- ThemeManager
- .test_edit_duplicate_confirmation_write_failure_rolls_back
- base.html

## God Nodes (most connected - your core abstractions)
1. `TestRoutes` - 356 edges
2. `TestAnalytics` - 198 edges
3. `connect_db()` - 121 edges
4. `TestDatabase` - 80 edges
5. `create_app()` - 61 edges
6. `load_knowledge()` - 48 edges
7. `list_mocks()` - 43 edges
8. `get_or_create_institute()` - 42 edges
9. `TestKnowledge` - 38 edges
10. `prepare_mocks()` - 35 edges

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

## Communities (41 total, 31 thin omitted)

### Community 2 - "analytics.py"
Cohesion: 0.08
Nodes (30): adjacent_block_change(), _block_summary(), combined_goal_summary(), combined_section_summary(), _date_range(), _difficulty_groups(), difficulty_summary(), evaluate_mock_goal() (+22 more)

### Community 3 - "TestDatabase"
Cohesion: 0.08
Nodes (9): mock_detail(), connect_db(), get_current_goals(), get_mock(), get_or_create_institute(), list_goal_versions(), list_institutes(), list_mocks() (+1 more)

### Community 4 - "load_knowledge"
Cohesion: 0.11
Nodes (13): _freeze(), get_active_pattern(), _get_record(), KnowledgeValidationError, load_knowledge(), _parse_iso_date(), _read_json(), _valid_exam_year() (+5 more)

### Community 5 - "database.py"
Cohesion: 0.13
Nodes (19): _build_schema(), _check_duplicate_mock(), _create_migration_backup(), create_mock(), delete_mock(), DuplicateMockError, _goal_history_query(), init_db() (+11 more)

### Community 14 - ".mock_post_data"
Cohesion: 0.06
Nodes (4): DeleteDialogParser, GoalHistoryParser, LayoutParser, MockFormParser

### Community 16 - ".assert_goal_integration"
Cohesion: 0.17
Nodes (3): MockDetailParser, gap(), signed()

### Community 18 - "HistoryComparisonParser"
Cohesion: 0.06
Nodes (4): HistoryComparisonParser, HistoryFilterParser, HistoryParser, SettingsParser

### Community 19 - "create_app"
Cohesion: 0.14
Nodes (20): _compare_goal_metrics(), compare_mocks_with_profiles(), create_app(), add_mock(), analytics_page(), duplicate_fingerprint(), edit_mock(), get_csrf_token() (+12 more)

### Community 30 - "ThemeManager"
Cohesion: 0.07
Nodes (5): TestThemeManager, read_tokens(), resolve(), TestThemes, ThemeManager

### Community 61 - "base.html"
Cohesion: 0.10
Nodes (9): createChart(), getPalette(), themeAxis(), closeNarrowSidebar(), isExpanded(), readSession(), setExpanded(), syncNavigation() (+1 more)

## Knowledge Gaps
- **31 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `TestRoutes` connect `TestRoutes` to `.assert_dashboard_context`, `.parse_history_comparison`, `TestDatabase`, `database.py`, `.test_edit_duplicate_confirmation_write_failure_rolls_back`, `load_knowledge`, `.seed_history_mock`, `.seed_goal_profile`, `.parse_history_filters`, `.mock_post_data`, `.seed_history_goal`, `.assert_goal_integration`, `HistoryComparisonParser`, `.parse_settings_ui`, `.prepare_edit_duplicate_warning`, `.parse_page`, `.post_theme`?**
  _High betweenness centrality (0.337) - this node is a cross-community bridge._
- **Should `TestRoutes` be split into smaller, more focused modules?**
  _Cohesion score 0.09090909090909091 - nodes in this community are weakly interconnected._
- **Why does `TestAnalytics` connect `TestAnalytics` to `.resolve_profile`, `analytics.py`, `.moving`, `load_knowledge`, `.worked_fixture`, `.adjacent_fixture`, `.make_matched_fixture`, `.insights`, `.combined_goal_fixture`?**
  _High betweenness centrality (0.213) - this node is a cross-community bridge._
- **Should `analytics.py` be split into smaller, more focused modules?**
  _Cohesion score 0.08022598870056497 - nodes in this community are weakly interconnected._
- **Why does `create_app()` connect `create_app` to `TestRoutes`, `analytics.py`, `TestDatabase`, `load_knowledge`, `database.py`, `.seed_goal_profile`, `.assert_goal_integration`, `.parse_page`, `ThemeManager`?**
  _High betweenness centrality (0.149) - this node is a cross-community bridge._
- **Should `TestDatabase` be split into smaller, more focused modules?**
  _Cohesion score 0.08030460366908965 - nodes in this community are weakly interconnected._
- **Should `load_knowledge` be split into smaller, more focused modules?**
  _Cohesion score 0.10505050505050505 - nodes in this community are weakly interconnected._