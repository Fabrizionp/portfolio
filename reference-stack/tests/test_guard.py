"""The guards around run_sql and query_metric: the parser layer, the DuckDB layer underneath it, the row cap and
the timeout. Each refusal must say what to do instead."""
from __future__ import annotations

import json
import time

import duckdb
import pytest

from mcp_server import tools, warehouse

ALLOWED = [
    "select count(*) from marts.fct_order_lines",
    "with c as (select channel_code from marts.dim_channel) select * from c",
    "select sku from marts.dim_product union all select sku from gold.gld_inventory_needs",
    "select * from reference_stack.marts.dim_channel",
    "from marts.dim_date select date_day limit 3",
    "select * from (with c as (select 1 as x from marts.dim_date) select * from c) as t",
    "with recursive r(n) as (select 1 union all select n + 1 from r where n < 3) select * from r",
    "with a as (select sku from marts.dim_product), b as (select * from a) select count(*) from b",
    "select count(*) from MARTS.dim_date",
]

REFUSED = {
    "select 1; select 2": "exactly one statement",
    "delete from marts.fct_orders": "only SELECT",
    "drop table gold.gld_inventory_needs": "only SELECT",
    "create table marts.x as select 1": "only SELECT",
    "insert into marts.dim_channel select * from marts.dim_channel": "only SELECT",
    "select * into marts.copy from marts.dim_channel": "does not parse",
    "attach 'other.duckdb'": "only SELECT",
    "pragma database_list": "only SELECT",
    "set threads = 8": "only SELECT",
    "copy marts.dim_channel to 'out.csv'": "only SELECT",
    "select * from raw.orders": "not published",
    "select * from silver.slv_order_lines": "not published",
    "select * from information_schema.tables": "not published",
    "select * from other_db.marts.dim_channel": "only the reference_stack database",
    "select * from fct_orders": "neither a published table nor a CTE",
    # a CTE name used outside the scope where the CTE is visible resolves to DuckDB's catalog views
    "with a as (select schema_name, table_name, estimated_size from duckdb_tables), duckdb_tables as (select 1) "
    "select * from a": "`duckdb_tables` is neither",
    "select database_name, path from duckdb_databases where exists "
    "(with duckdb_databases as (select 1) select 1 from duckdb_databases)": "`duckdb_databases` is neither",
    "select schema_name, view_name, sql from duckdb_views where exists "
    "(with duckdb_views as (select 1) select 1 from duckdb_views)": "`duckdb_views` is neither",
    "select table_name, column_name from duckdb_columns where exists "
    "(with duckdb_columns as (select 1) select 1 from duckdb_columns)": "`duckdb_columns` is neither",
    "select name, setting from pg_settings where exists "
    "(with pg_settings as (select 1) select 1 from pg_settings)": "`pg_settings` is neither",
    "select type, name from sqlite_master where exists "
    "(with sqlite_master as (select 1) select 1 from sqlite_master)": "`sqlite_master` is neither",
    "select * from slv_orders where exists (with slv_orders as (select 1) select 1 from slv_orders)":
        "`slv_orders` is neither",
    # a recursive CTE's anchor is bound before the CTE exists, so a catalog view there must not pass as the CTE
    "with recursive duckdb_tables as (select schema_name, table_name from duckdb_tables union all "
    "select schema_name, table_name from duckdb_tables where false) select * from duckdb_tables":
        "`duckdb_tables` is neither",
    "with recursive duckdb_databases as (select database_name, path from duckdb_databases union all "
    "select database_name, path from duckdb_databases where false) select * from duckdb_databases":
        "`duckdb_databases` is neither",
    "with recursive pg_settings as (select name, setting from pg_settings union all "
    "select name, setting from pg_settings where false) select * from pg_settings": "`pg_settings` is neither",
    "select * from (with recursive duckdb_columns as (select table_name, column_name from duckdb_columns "
    "union all select table_name, column_name from duckdb_columns where false) select * from duckdb_columns)":
        "`duckdb_columns` is neither",
    # functions that bind SQL text against the catalog
    "select substr(json_serialize_plan('select * from silver.slv_orders'), 1, 2000) as p":
        "function `json_serialize_plan`",
    "select json_serialize_plan('select count(*) from silver.slv_orders', optimize := true) as p":
        "function `json_serialize_plan`",
    # functions that expose settings (local paths), variables, secrets or the catalog
    "select current_setting('temp_directory') as t": "function `current_setting`",
    "select current_schemas(true) as s": "function `current_schemas`",
    "select getvariable('x') as v": "function `getvariable`",
    "select which_secret('s3://bucket/key', 's3') as s": "function `which_secret`",
    "select count(*) from marts.dim_date where current_setting('home_directory') is not null":
        "function `current_setting`",
    # a string the DuckDB tokenizer ends earlier than sqlglot's must not hide a table
    "select 'a\\' as x, (select count(*) from silver.slv_orders) as n --'": "not published",
    "select $$ $$ as x, (select count(*) from silver.slv_orders) as n": "not published",
    "select * from 'dbt/seeds/products.csv'": "neither a published table nor a CTE",
    "select * from system.main.duckdb_settings": "only the reference_stack database",
    "summarize marts.dim_date": "only SELECT",
    "describe marts.dim_date": "only SELECT",
    "show tables": "only SELECT",
    "explain select * from marts.dim_date": "only SELECT",
    "select * from query_table('silver.slv_orders')": "table functions",
    "select * from read_csv('dbt/seeds/orders.csv')": "table functions",
    "select * from read_parquet('x.parquet')": "table functions",
    "select * from glob('*')": "table functions",
    "selec * from marts.dim_channel": "does not parse",
}


@pytest.mark.parametrize("sql", ALLOWED)
def test_published_selects_pass_the_parser(sql: str) -> None:
    assert all(r.split(".")[0] in warehouse.ALLOWED_SCHEMAS for r in warehouse.check_select(sql))


@pytest.mark.parametrize("sql,reason", REFUSED.items(), ids=list(REFUSED))
def test_everything_else_is_refused_with_a_reason(sql: str, reason: str) -> None:
    with pytest.raises(warehouse.RefusedError, match=reason.replace("`", ".")):
        tools.run_sql(sql)


@pytest.mark.parametrize("sql", [
    "create table marts.x as select 1",
    "attach 'other.duckdb' as other",
    "copy (select 1) to 'out.csv'",
    "select * from read_csv('dbt/seeds/orders.csv')",
    "install httpfs",
    "set enable_external_access = true",
])
def test_the_connection_refuses_writes_and_file_access_even_without_the_parser(sql: str) -> None:
    con = warehouse.connect()
    try:
        with pytest.raises(duckdb.Error):
            con.execute(sql)
    finally:
        con.close()


def test_rows_are_capped_and_truncation_is_reported() -> None:
    answer = tools.run_sql("select order_id from marts.fct_orders order by order_id", max_rows=5)
    assert answer["row_count"] == 5 and answer["truncated"] is True
    assert answer["rows"][0] == {"order_id": "O100001"}
    for bad in (5000, 0, True):
        with pytest.raises(warehouse.RefusedError, match="max_rows"):
            tools.run_sql("select 1 as one from marts.dim_channel", max_rows=bad)


def test_non_finite_numbers_come_back_as_null() -> None:
    answer = tools.run_sql("select 'nan'::double as a, 'inf'::double as b from marts.dim_channel limit 1")
    assert answer["rows"] == [{"a": None, "b": None}]


def test_the_response_is_capped_in_bytes_and_long_strings_are_cut(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REFERENCE_STACK_MAX_RESPONSE_BYTES", "50000")
    answer = tools.run_sql("select repeat('x', 1000000) as s from marts.fct_order_lines", max_rows=1000)
    assert answer["truncated"] is True and answer["strings_truncated"] is True
    assert len(answer["rows"][0]["s"]) == warehouse.MAX_CELL_ITEMS
    assert len(json.dumps(answer["rows"])) <= 50000
    assert answer["limits"]["max_response_bytes"] == 50000


def test_a_runaway_query_is_killed_at_the_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REFERENCE_STACK_QUERY_TIMEOUT", "1")
    for sql in ("select list_sum(range(2000000000)) as s",
                "select count(*) as n from marts.fct_order_lines as a, marts.fct_order_lines as b, "
                "marts.fct_order_lines as c"):
        started = time.monotonic()
        with pytest.raises(warehouse.RefusedError, match="longer than 1 s"):
            tools.run_sql(sql)
        assert time.monotonic() - started < 5


def test_query_metric_has_the_same_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REFERENCE_STACK_QUERY_TIMEOUT", "0.01")
    with pytest.raises(warehouse.RefusedError, match="longer than"):
        tools.query_metric(["net_revenue"], group_by=["metric_time__day", "product__sku"])


@pytest.mark.parametrize("arguments,reason", [
    ({"metrics": ["revenue"]}, "unknown metric"),
    ({"metrics": ["net_revenue"], "group_by": ["channel"]}, "not a group-by name"),
    ({"metrics": ["net_revenue"], "filters": {"channel__channel_code": "{{ 1 }}"}}, "cannot contain"),
    ({"metrics": ["net_revenue"], "filters": {"channel code": "FBA"}}, "not a dimension name"),
    ({"metrics": ["net_revenue"], "start_date": "October"}, "YYYY-MM-DD"),
    ({"metrics": ["net_revenue"], "start_date": "2026-10-31", "end_date": "2026-10-01"}, "after end_date"),
    ({"metrics": ["net_revenue"], "order_by": ["-units"]}, "order_by"),
    ({"metrics": ["net_revenue"], "limit": 0}, "limit"),
    ({"metrics": ["net_revenue"], "limit": True}, "limit"),
    ({"metrics": ["net_revenue"], "filters": {"channel__channel_code": float("nan")}}, "finite"),
    ({"metrics": ["net_revenue"], "filters": {"channel__channel_code": float("inf")}}, "finite"),
    ({"metrics": ["net_revenue"], "filters": {"channel__channel_code": ["x"] * 101}}, "1 to 100 values"),
])
def test_query_metric_refuses_bad_arguments(arguments: dict, reason: str) -> None:
    with pytest.raises(warehouse.RefusedError, match=reason):
        tools.query_metric(**arguments)


def test_a_quote_in_a_filter_value_stays_a_value() -> None:
    answer = tools.query_metric(["net_revenue"], filters={"channel__channel_code": "FBA' or 1=1 --"})
    assert answer["rows"] == [{"net_revenue": None}]


def test_query_metric_reads_only_the_marts() -> None:
    answer = tools.query_metric(["average_order_value"], group_by=["channel__channel_code"])
    assert answer["provenance"]["relations"] == ["marts.dim_channel", "marts.fct_order_lines", "marts.fct_orders"]
    assert answer["provenance"]["metrics"] == [{"name": "average_order_value", "definition": "net_revenue / orders"}]


def test_a_build_holding_the_file_gets_a_refusal_that_says_so() -> None:
    writer = duckdb.connect(str(warehouse.DB_PATH))          # what a running dbt build looks like
    try:
        with pytest.raises(warehouse.RefusedError, match="another process"):
            warehouse.execute("select 1 as one", 1)
    finally:
        writer.close()
