# Graph Report - mba_cet_tracker  (2027-01-02)

## Corpus Check
- 47 files · ~103,407 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .csv 1, .zip 1)

## Summary
- 1309 nodes · 4217 edges · 55 communities (19 shown, 36 thin omitted)
- Extraction: 99% EXTRACTED · 1% INFERRED · 0% AMBIGUOUS · INFERRED: 45 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `438295af`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- TestRoutes
- TestAnalytics
- analytics.py
- TestDatabase
- app.py
- TestManualBackupRoutes
- .seed_goal_profile
- .mock_post_data
- TestRestore
- .make_mock
- HistoryComparisonParser
- navigation.js
- .prepare_edit_duplicate_warning
- ThemeManager
- TestRestoreRoutes
- database.py
- app.py
- TestRestorePreviewRoutes
- TestRestorePreview
- .assert_goal_integration
- TestBackupPolicy
- TestBackup
- test_server_shutdown.py
- backup_db
- TestAutomaticBackupRoutes
- init_db
- EditFormParser
- backup_restore.js
- json
- charts.js

## God Nodes (most connected - your core abstractions)
1. `TestRoutes` - 391 edges
2. `TestAnalytics` - 198 edges
3. `connect_db()` - 183 edges
4. `create_app()` - 89 edges
5. `TestDatabase` - 80 edges
6. `get_or_create_institute()` - 56 edges
7. `load_knowledge()` - 48 edges
8. `list_mocks()` - 44 edges
9. `list_institutes()` - 40 edges
10. `TestKnowledge` - 38 edges

## Surprising Connections (you probably didn't know these)
- `check_write_lock()` --calls--> `connect_db()`  [EXTRACTED]
  tests/test_restore.py → database.py
- `TestDatabase` --uses--> `DuplicateMockError`  [INFERRED]
  tests/test_database.py → database.py
- `fail_after_insert()` --calls--> `save_goals()`  [EXTRACTED]
  tests/test_routes.py → database.py
- `fail_backup_validation()` --calls--> `_validate_schema()`  [EXTRACTED]
  tests/test_database.py → database.py
- `fail_after_upgrade()` --calls--> `_validate_schema()`  [EXTRACTED]
  tests/test_database.py → database.py

## Import Cycles
- None detected.

## Communities (55 total, 36 thin omitted)

### Community 2 - "analytics.py"
Cohesion: 0.06
Nodes (48): adjacent_block_change(), _block_summary(), combined_goal_summary(), combined_section_summary(), _compare_goal_metrics(), compare_mocks_with_profiles(), _date_range(), _difficulty_groups() (+40 more)

### Community 3 - "TestDatabase"
Cohesion: 0.06
Nodes (20): add_mock(), duplicate_fingerprint(), edit_mock(), goals_page(), mock_detail(), remove_mock(), render_goals_page(), render_mock_form() (+12 more)

### Community 4 - "app.py"
Cohesion: 0.11
Nodes (15): _freeze(), get_active_pattern(), get_analysis_defaults(), _get_record(), get_section_strategies(), KnowledgeValidationError, load_knowledge(), _parse_iso_date() (+7 more)

### Community 5 - "TestManualBackupRoutes"
Cohesion: 0.11
Nodes (3): FormParser, TestManualBackupRoutes, TestShutdownRoutes

### Community 11 - ".seed_goal_profile"
Cohesion: 0.07
Nodes (3): GoalsFormParser, fail_after_insert(), fail_after_insert()

### Community 14 - ".mock_post_data"
Cohesion: 0.11
Nodes (3): DeleteDialogParser, GoalHistoryParser, LayoutParser

### Community 16 - "TestRestore"
Cohesion: 0.23
Nodes (3): TestRestore, check_write_lock(), fast_connect()

### Community 18 - "HistoryComparisonParser"
Cohesion: 0.06
Nodes (4): HistoryComparisonParser, HistoryFilterParser, HistoryParser, SettingsParser

### Community 19 - "navigation.js"
Cohesion: 0.39
Nodes (5): closeNarrowSidebar(), isExpanded(), readSession(), setExpanded(), syncNavigation()

### Community 30 - "ThemeManager"
Cohesion: 0.07
Nodes (4): TestThemeManager, resolve(), TestThemes, ThemeManager

### Community 35 - "TestRestoreRoutes"
Cohesion: 0.17
Nodes (3): RestoreFormParser, TestRestoreRoutes, read()

### Community 36 - "database.py"
Cohesion: 0.15
Nodes (23): _backup_file_state(), _build_schema(), _check_duplicate_mock(), create_mock(), _current_backup_is_valid(), _goal_history_query(), _mock_identity(), normalize_institute_name() (+15 more)

### Community 39 - "app.py"
Cohesion: 0.11
Nodes (6): DuplicateMockError, InvalidBackupError, preview_restore(), RestoreConflictError, RestoreFailedError, run_server()

### Community 42 - ".assert_goal_integration"
Cohesion: 0.17
Nodes (3): MockDetailParser, gap(), signed()

### Community 45 - "test_server_shutdown.py"
Cohesion: 0.14
Nodes (4): TestServerShutdown, contrast(), luminance(), read_tokens()

### Community 46 - "backup_db"
Cohesion: 0.19
Nodes (7): settings_page(), backup_db(), backup_directory(), _backup_time(), list_backups(), maybe_create_automatic_backup(), resolve_backup_selection()

### Community 49 - "init_db"
Cohesion: 0.22
Nodes (5): _create_migration_backup(), init_db(), _validate_schema(), fail_backup_validation(), fail_after_upgrade()

### Community 51 - "backup_restore.js"
Cohesion: 0.33
Nodes (5): restoreCancel, restoreDialog, restoreInput, restoreOpen, restoreSubmit

### Community 61 - "charts.js"
Cohesion: 0.28
Nodes (4): createChart(), getPalette(), themeAxis(), TestChartAssets

## Knowledge Gaps
- **36 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `connect_db()` connect `TestDatabase` to `TestRoutes`, `analytics.py`, `TestManualBackupRoutes`, `.seed_history_mock`, `.seed_goal_profile`, `.parse_history_filters`, `.seed_history_goal`, `TestRestore`, `.parse_settings_ui`, `.prepare_edit_duplicate_warning`, `.seed_dashboard_context`, `TestRestoreRoutes`, `database.py`, `test_routes.py`, `app.py`, `TestRestorePreviewRoutes`, `TestRestorePreview`, `.assert_goal_integration`, `TestBackupPolicy`, `TestBackup`, `test_server_shutdown.py`, `backup_db`, `TestAutomaticBackupRoutes`, `init_db`, `json`?**
  _High betweenness centrality (0.307) - this node is a cross-community bridge._
- **Are the 5 inferred relationships involving `create_app()` (e.g. with `serialized_wsgi_app()` and `DuplicateMockError`) actually correct?**
  _`create_app()` has 5 INFERRED edges - model-reasoned connections that need verification._
- **Should `TestRoutes` be split into smaller, more focused modules?**
  _Cohesion score 0.08695652173913043 - nodes in this community are weakly interconnected._
- **Why does `TestRoutes` connect `TestRoutes` to `.seed_dashboard_context`, `TestDatabase`, `app.py`, `test_routes.py`, `.seed_history_mock`, `.seed_goal_profile`, `.assert_goal_integration`, `.parse_history_filters`, `.seed_history_goal`, `HistoryComparisonParser`, `EditFormParser`, `.parse_settings_ui`, `.parse_mock_form`, `.prepare_edit_duplicate_warning`, `.parse_page`, `.post_theme`?**
  _High betweenness centrality (0.266) - this node is a cross-community bridge._
- **Should `TestAnalytics` be split into smaller, more focused modules?**
  _Cohesion score 0.08139534883720931 - nodes in this community are weakly interconnected._
- **Why does `TestAnalytics` connect `TestAnalytics` to `analytics.py`, `app.py`, `.worked_fixture`, `.adjacent_fixture`, `.make_matched_fixture`, `.insights`, `.combined_goal_fixture`, `.summarize`, `.make_mock`?**
  _High betweenness centrality (0.149) - this node is a cross-community bridge._
- **Should `analytics.py` be split into smaller, more focused modules?**
  _Cohesion score 0.05506549051055867 - nodes in this community are weakly interconnected._