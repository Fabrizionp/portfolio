"""The reconciliation test bites: on a copy of the build, one cent added to one order line makes
assert_marts_reconcile_to_gold return exactly that day and channel. The SQL is the one dbt compiled."""
from __future__ import annotations

import shutil
from pathlib import Path

import duckdb
import pytest

from mcp_server import warehouse

COMPILED = warehouse.TARGET_DIR / "compiled" / "reference_stack" / "tests"


@pytest.fixture()
def build_copy(tmp_path: Path) -> duckdb.DuckDBPyConnection:
    copy = tmp_path / warehouse.DB_PATH.name          # same file name, so the catalog in the compiled SQL resolves
    shutil.copyfile(warehouse.DB_PATH, copy)
    con = duckdb.connect(str(copy))
    yield con
    con.close()


def failing_rows(con: duckdb.DuckDBPyConnection, test: str) -> list[tuple]:
    return con.execute((COMPILED / f"{test}.sql").read_text(encoding="utf8")).fetchall()


def test_a_cent_on_one_line_fails_the_reconciliation(build_copy: duckdb.DuckDBPyConnection) -> None:
    assert failing_rows(build_copy, "assert_marts_reconcile_to_gold") == []
    build_copy.execute("""
        update marts.fct_order_lines set net_revenue = net_revenue + 0.01
        where order_line_key = (select min(order_line_key) from marts.fct_order_lines)
    """)
    rows = failing_rows(build_copy, "assert_marts_reconcile_to_gold")
    assert len(rows) == 1
    _, _, marts_revenue, gold_revenue, _, _ = rows[0]
    assert abs(float(marts_revenue - gold_revenue) - 0.01) < 1e-9


def test_a_line_lost_in_the_fact_fails_both_fact_tests(build_copy: duckdb.DuckDBPyConnection) -> None:
    build_copy.execute("""
        delete from marts.fct_order_lines
        where order_line_key = (select max(order_line_key) from marts.fct_order_lines)
    """)
    assert len(failing_rows(build_copy, "assert_marts_reconcile_to_gold")) == 1
    assert len(failing_rows(build_copy, "assert_order_fact_matches_line_fact")) == 1
