# Reference stack · roadmap

A public, runnable reproduction of the patterns in the case studies, on synthetic data, written from scratch
for this portfolio (no client code). It exists so a reviewer can clone it and see the practices run, not just
read about them. It lives in this directory and grows wave by wave; [README.md](README.md) documents what runs
today.

## Status

| Phase | Scope | State |
|---|---|---|
| 1 | Portfolio hub (this repository): case studies, practices, demos | done |
| 2 | Runnable dbt project, semantic layer, agent access, warehouses, orchestration, CI gates | **wave 1 done (2026-11-04)**: dbt on DuckDB, Bronze/Silver/Gold, Gold contracts, the build gate. **Wave 2 done (2026-12-12)**: star schema, dbt Semantic Layer, read-only MCP server, evaluation set, SQL lint, CLAUDE.md and a hook. Waves 3 and 4 planned |
| 3 | BI layer over the semantic layer: Lightdash, Power BI | planned |
| later | Contract file with generated TypeScript types, shadow-build zero-diff gate, governance workflows, a PySpark variant of Silver and a Kafka to Iceberg micro-stream | not scheduled; target postings ask for these less often |

## Next waves

1. **Wave 3 · warehouses.** Cross-database SQL (dbt's `dateadd`, `cast`, `date_trunc` macros in place of the DuckDB
   syntax), Snowflake and BigQuery targets in `profiles.yml` driven by environment variables, and the same build
   recorded against a trial account of each.
2. **Wave 4 · orchestration.** Dagster definitions (dbt assets, a schedule, the manifest-driven closure sensor as a
   pure function with tests, a failure alert) and the same project as an Airflow DAG with Astronomer Cosmos.
3. **Phase 3 · BI.** A Lightdash project and a Power BI model (PBIP/TMDL) that read the metric definitions of the
   semantic layer instead of redefining them.

## Acceptance criteria (EARS, each with its verification)

Delivered:

- **AC-1** The project SHALL build from a fresh clone with `pip install` and `dbt build` in under two minutes.
  → `timeout 120 dbt build` in CI. **Met in wave 1**; with the marts, 10 to 17 s on a laptop (99 steps).
- **AC-7** The README SHALL carry the architecture diagram and a table of which case-study pattern each directory
  reproduces. **Met in wave 1, extended in wave 2** (star schema diagram, MCP and evaluation sections).
- **AC-8** WHEN the loads arrive in two parts (a first build through October 31, a second with the rest), the
  incremental result SHALL equal one full build, and a third build SHALL change nothing. → CI replays the loads
  with `loaded_through` and compares the committed samples (written by one full build) after the second and the
  third build. **Met in wave 1 for reruns; extended in wave 2 to late loads**, including a cancellation that arrives
  three months after its lines.
- **AC-9** The order-line fact SHALL reconcile to Gold to the cent for every day and channel. →
  `assert_marts_reconcile_to_gold` in `dbt build`; `tests/test_reconciliation.py` shows it fails when one line moves
  by one cent. **Met in wave 2.**
- **AC-10** WHEN a metric, entity or dimension does not resolve against the build, the PR SHALL fail. →
  `mf validate-configs` in CI (semantic and warehouse validations; 0 errors). **Met in wave 2.**
- **AC-11** The MCP server SHALL NOT write to the database, read a file, read an unpublished schema or catalog view,
  or return a setting; IF a request would, THEN it SHALL refuse and say what to do instead. →
  `tests/test_guard.py` (81 cases, including CTE-shadowed and recursive-anchor catalog views, `current_setting`, `json_serialize_plan` and quoting tricks) and the
  four refusal cases of the evaluation set. **Met in wave 2.**
- **AC-19** WHEN an agent's query runs past the deadline, the server SHALL stop it; the rows of an answer SHALL NOT
  exceed 1 MB of JSON, and every cut SHALL be flagged. → `tests/test_guard.py` kills `list_sum(range(2000000000))`
  and a triple cross join at a 1 s deadline and caps 1,000 rows of 1 MB strings. **Met in wave 2.**
- **AC-12** Every MCP answer SHALL carry its provenance: `as_of_date`, the dbt invocation, the metric definitions or
  the relations read, and for a metric query the compiled SQL. → asserted on every evaluation case;
  `samples/mcp_query_metric.md`. **Met in wave 2.**
- **AC-13** WHEN the evaluation set runs, every case SHALL match its expected answer, computed by SQL that does not
  read the marts (money within half a cent). → `tests/test_evals.py` in CI: 27 of 27, plus a parse of every expected
  query that fails if it reads the marts. **Met in wave 2.**
- **AC-14** IF Claude Code edits a seed CSV or a sample by hand, THEN the hook SHALL block the edit and name the
  command that regenerates the file; IF it cannot read the call or find a Python, THEN it SHALL block. →
  `tests/test_claude_hook.py` (21 cases). **Met in wave 2.**
- **AC-15** The SQL of models and tests SHALL pass sqlfluff with the dbt templater. → `sqlfluff lint` in CI.
  **Met in wave 2.**

Planned:

- **AC-16** WHEN the target is Snowflake or BigQuery, `dbt build` SHALL produce the same row counts and pass the
  same reconciliation tests as on DuckDB. → a recorded run per warehouse; `dbt parse` for both targets in CI,
  without credentials. Wave 3.
- **AC-5** The closure sensor SHALL select exactly the assets downstream of the changed table, traversing but not
  selecting ephemeral models. → pytest over a stub manifest. Wave 4.
- **AC-17** The Airflow DAG SHALL import without errors and hold one task group per dbt layer. → a DAG import
  test in pytest. Wave 4.
- **AC-18** A number on a Lightdash or Power BI page SHALL equal `query_metric` for the same question. → a
  reconciliation script over exported values. Phase 3.

Later, kept from the first plan: **AC-2** (a contract change fails the PR through `contract.yml`), **AC-3** (shadow
build reports zero diff per channel, or the channel, SKU count and delta), **AC-4** (`pr-size` fails above 300
counted lines without the `large-pr` label), **AC-6** (the AI review job ends with a notice and no cost when the key
is absent).

## Build plan

Each wave is one card, one branch, one PR, under the playbook. Agents execute; I review and merge.

1. ✓ Synthetic data generator, Bronze/Silver/Gold on DuckDB, tests, the build gate.
2. ✓ Star schema, semantic layer, MCP server, evaluation set, sqlfluff, CLAUDE.md and the hook.
3. Cross-database SQL and the Snowflake and BigQuery targets.
4. Dagster definitions with the closure sensor; the Airflow (Cosmos) variant.
5. Phase 3: Lightdash and Power BI over the semantic layer.
