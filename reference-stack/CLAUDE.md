# CLAUDE.md · how an AI coding agent works in the reference stack

A dbt project on DuckDB over synthetic data: raw seeds, Bronze views, Silver, Gold and a marts star schema with
the dbt Semantic Layer on top, plus a read-only MCP server and an evaluation set. Read `README.md` for the design
and `ROADMAP.md` for what comes next. This file is the working agreement.

## Commands (run from `reference-stack/`, in a venv, exactly as CI runs them)

```bash
pip install -r requirements-dev.txt -c constraints.txt
python data/generate.py --check                    # seeds match the generator
cd dbt
dbt deps --profiles-dir .
dbt build --profiles-dir . --vars '{loaded_through: "2026-10-31 23:59:59"}'   # first load, as CI replays it
dbt build --profiles-dir .                         # the later loads, incrementally
cd ..
python scripts/export_samples.py --check           # committed samples match the build
cd dbt
dbt build --profiles-dir .                         # a third build must change nothing
sqlfluff lint models tests                         # SQL lint, dbt templater (config in dbt/.sqlfluff)
mf validate-configs                                # semantic layer, including the checks against DuckDB
dbt docs generate --static --profiles-dir .        # the docs site CI publishes
cd ..
python -m pytest                                   # evaluation set, guards, MCP protocol, hook
```

After changing the generator or a model, regenerate with `python data/generate.py`, `dbt build --profiles-dir .`
and `python scripts/export_samples.py`; `dbt parse --profiles-dir .` is enough to check YAML. A change is done when
every command above passes. On Windows set `PYTHONUTF8=1` before `mf` (its spinner needs UTF-8). If dbt reports two
metrics with the same name right after a YAML edit, it is partial parsing: add `--no-partial-parse` (for sqlfluff,
delete `dbt/target/sqlfluff/`).

**What loads when.** `.claude/settings.json` (the allowlist of exactly these commands, the deny rules for
`--add-package`, `--target` and `--library-path`, and the hook below) loads only when Claude Code is started in
`reference-stack/`. Started at the repository root, Claude Code still reads this file when it touches a file here,
but the hook and the allowlist do not apply; CI's `--check` steps still do.

## Rules

1. **Seeds are generated.** Never edit `dbt/seeds/*.csv`. Change `data/generate.py`, run it, rebuild. A Claude
   Code hook (`.claude/hooks/protect_generated.py`, started with python3 or python by `protect_generated.sh`)
   blocks hand edits, and blocks when it cannot read the call; CI's `--check` blocks the rest.
2. **Samples are generated.** Never edit `samples/*.md`; run `python scripts/export_samples.py` after the build.
   The same hook blocks hand edits.
3. **Contracts change only with a version bump.** Gold and marts have enforced contracts. Adding a column means
   adding it to the YAML too. Renaming, retyping or removing a column is a breaking change: add a new dbt model
   version (`versions:` in the YAML), keep the old one until its readers move, and record it in `CHANGELOG.md`.
4. **A metric never changes meaning under the same name.** Edit definitions in `dbt/models/marts/_marts.yml` and
   `_metrics.yml`; a different calculation gets a new name. Run `mf validate-configs` and the evaluation set.
5. **Evaluation answers are independent.** Expected SQL in `evals/questions.yml` reads Silver, Bronze or Gold,
   never the marts. Never change an expected answer to make a case pass: fix the model, or explain in the PR why
   the question was wrong.
6. **The MCP server stays read-only.** No write path, no new schema in `ALLOWED_SCHEMAS`, no table functions,
   no raising the row cap or the timeout without a reason in the PR. Every tool answer carries `provenance`.
7. **Reconciliation before a number ships.** A new fact or metric comes with a test that ties it to Gold or Silver
   to the cent, like `assert_marts_reconcile_to_gold`.
8. **Stay in scope.** Work inside `reference-stack/` and `.github/workflows/reference-stack.yml`. The rest of the
   repository (case studies, practices, demos, the root README) is reviewed prose; change it in its own PR.

## Writing

Plain, precise English. Numbers in docs are ones you measured, with the command that produced them. No em dashes.
Every Mermaid diagram must parse (the `checks` workflow renders them). Do not claim in a README what you did not run.

## Git

One change per branch and pull request; never commit to `main`. Conventional Commits, lowercase subject
(`feat:`, `fix:`, `ci:`, `docs:`, `refactor:`, `chore:`); the PR title is checked in CI and becomes the squash commit.
