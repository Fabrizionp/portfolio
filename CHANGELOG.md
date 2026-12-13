# Changelog

All notable changes to this portfolio. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the versions follow [Semantic Versioning](https://semver.org/): a new case study or practice is a minor
version, a correction is a patch.

## [1.5.1] · 2026-12-13

### Changed
- README: the experience line follows the CV (Data Team Lead at Trinity BI, promoted from Senior Data Analyst), the
  opening describes the role as lead and hands-on, and the "also" line under the case studies is removed.

## [1.5.0] · 2026-12-12

### Added
- `reference-stack/`, wave 2 of Phase 2: a star schema next to Gold (`dim_date`, `dim_product`, `dim_channel`,
  `fct_order_lines`, `fct_orders`, `fct_inventory_daily`) with enforced contracts, key constraints, a relationships
  test on every foreign key and a reconciliation to Gold to the cent; the dbt Semantic Layer on those models
  (MetricFlow, dbt's v2 YAML, 19 metrics, `dim_date` as the time spine), including `returned_revenue` and
  `net_revenue_after_returns`.
- A read-only MCP server (`python -m mcp_server`, official `mcp` SDK): `list_metrics`, `describe_metric`,
  `query_metric` (compiled by MetricFlow), `list_tables` and a guarded `run_sql`, with provenance on every answer;
  each query runs in a child process killed at a 10 s deadline, with the answer capped at 1 MB; connection
  snippets for Claude Code and Claude Desktop.
- `evals/questions.yml`: 27 business questions with the tool call and an expected answer computed by SQL that
  never reads the marts (three recomputed from Bronze); pytest runs them with the guard, protocol, reconciliation,
  hook and catalog tests (162 tests).
- `reference-stack/CLAUDE.md` and `.claude/settings.json`: an allowlist of exact commands, deny rules, and a hook
  that blocks hand edits of generated files and fails closed.
- sqlfluff with the dbt templater (`dbt/.sqlfluff`); `samples/mcp_query_metric.md`; `constraints.txt` with every
  transitive package pinned.

### Changed
- The `reference-stack` workflow replays the loads in two builds (through October 31, then the rest), checks the
  samples after the second and a third build, and also runs sqlfluff, `mf validate-configs`, `dbt docs generate`
  and pytest. The `pages` workflow scopes its write permissions to the deploy job.
- Models and tests reformatted to the lint rules; every published column described.
- Reference-stack README and roadmap: wave 2 delivered (AC-9 to AC-15 and AC-19 met); next waves are warehouses
  (Snowflake, BigQuery), orchestration (Dagster, Airflow with Cosmos) and a BI layer over the semantic layer.

### Fixed (from an independent review before release)
- `run_sql`: a CTE name used outside its scope no longer reaches DuckDB's catalog views; `current_setting` and
  similar functions are refused; a quoting trick can no longer hide a table from the guard.
- The query timeout and the row cap now bound time and size for real.
- A cancellation that arrives after its lines' lookback window now removes them in an incremental build.
- `tools/check-mermaid.mjs` finds diagrams in CRLF checkouts.

## [1.4.0] · 2026-12-12

### Added
- An "At a glance" box at the top of every case study: problem, what I built, business result, my role, stack.
- README: an "In 30 seconds" opening (roles sought, three results, stack) and a table that maps what a job
  posting asks for to the case study that proves it.
- `LICENSE-CONTENT.md`.
- GitHub Actions `pages` workflow and `site/index.html`: a landing page, the dbt docs of the reference stack
  (models, tests, lineage) built from a fresh clone, and the three demo pages, published on GitHub Pages.

### Changed
- Positioning: Analytics Engineer · Data Engineer; role lines updated in every case study.
- README: case studies split into analytics engineering and "beyond analytics engineering"; results restated
  with their numbers (the CS-04 cost fixes went live on 2026-10-29 and 2026-11-18; the CS-04 container cost is
  labeled as the container only).
- US English spelling and percentages written without a space.
- CS-05 (Laboris AI) rewritten at business level: the problem, outcomes, a block-level architecture and
  governance; the detailed design is proprietary and left for technical interviews.
- The case-study table in the README states business results; engineering counts stay inside each case study.
- Written content and diagrams move from CC BY 4.0 to CC BY-NC-ND 4.0; code stays MIT.

### Fixed
- The LinkedIn link pointed to a profile address that does not exist.

### Removed
- `LICENSE-CC-BY-4.0.txt`, replaced by `LICENSE-CONTENT.md`.

## [1.3.0] · 2026-11-04

### Added
- `reference-stack/`, wave 1 of Phase 2: a runnable dbt Medallion project on DuckDB over deterministic synthetic
  data (five seeds, five Bronze views, three Silver tables where late corrections and status changes are resolved,
  two Gold tables under enforced contracts, one status rule and one reorder macro, 45 tests), `data/generate.py`
  with a drift check, `scripts/export_samples.py` with a drift check, and the Gold samples in `samples/`.
- GitHub Actions `reference-stack` workflow: seeds compared with the generator, `dbt build` from a fresh clone
  under a two-minute budget, a second build, samples compared with the build.

### Changed
- README and roadmap: the reference stack is runnable; AC-1 and AC-7 met, AC-8 (idempotent rebuild) added and met.

## [1.2.2] · 2026-11-03

### Changed
- The checks rerun when a pull request title is edited.

## [1.2.1] · 2026-11-02

### Fixed
- `LICENSE` is plain MIT so GitHub detects it; the content license note lives in the README and in `LICENSE-CC-BY-4.0.txt`.

## [1.2.0] · 2026-11-02

### Added
- `tools/`: link check, Mermaid parse-and-render check, demo render check (the same three checks a reader would run).
- GitHub Actions `checks` workflow on every pull request and on `main`, with a Conventional Commits title check.
- MIT license for the code and CC BY 4.0 for the written content and diagrams.
- This changelog, and tags for the earlier versions.

## [1.1.1] · 2026-11-02

### Changed
- README opens with production platforms and data products; roadmap phase 4 adds a Kafka to Iceberg micro-stream.

## [1.1.0] · 2026-11-02

### Changed
- Every case study reviewed against its repository and deepened by mechanism (problem, decision, mechanism, proof).
- CS-05 deepened.
- The agentic delivery playbook rewritten as spec-driven and human-guided: nine stages, risk tiers, Definitions of
  Ready and Done, a RACI table, sources.
- The Power BI demo rebuilt in the design language of a production sales dashboard, with a customer map.
- All diagrams redrawn in one shared style; the three demo pages made to reconcile their own totals.

### Removed
- The job-fit matrix (it named employers and verdicts).

## [1.0.0] · 2026-11-02

### Added
- The hub: seven case studies, two practice documents, the reference-stack roadmap, three synthetic-data demos
  and their screenshots.

[1.5.1]: https://github.com/Fabrizionp/portfolio/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/Fabrizionp/portfolio/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/Fabrizionp/portfolio/releases/tag/v1.4.0
