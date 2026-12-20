# Graph Report - mba_cet_tracker  (2026-12-20)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 13 nodes · 15 edges · 3 communities (0 shown, 3 thin omitted)
- Extraction: 100% EXTRACTED · 0% INFERRED · 0% AMBIGUOUS
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- TestRoutes
- create_app

## God Nodes (most connected - your core abstractions)
1. `TestRoutes` - 6 edges
2. `create_app()` - 4 edges

## Surprising Connections (you probably didn't know these)
- None detected - all connections are within the same source files.

## Import Cycles
- None detected.

## Communities (3 total, 3 thin omitted)

## Knowledge Gaps
- **3 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `TestRoutes` connect `TestRoutes` to `test_routes.py`, `create_app`?**
  _High betweenness centrality (0.596) - this node is a cross-community bridge._
- **Why does `create_app()` connect `create_app` to `test_routes.py`?**
  _High betweenness centrality (0.222) - this node is a cross-community bridge._