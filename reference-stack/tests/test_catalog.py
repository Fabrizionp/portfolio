"""What list_tables gives an agent (and the dbt docs give a reader): every published table and column described."""
from __future__ import annotations

from mcp_server import tools, warehouse


def test_every_published_column_has_a_description() -> None:
    tables = tools.list_tables()["tables"]
    assert {t["table"].split(".")[0] for t in tables} == set(warehouse.ALLOWED_SCHEMAS)
    missing = [f"{t['table']}.{c['name']}" for t in tables for c in t["columns"] if not c["description"].strip()]
    assert not missing, f"columns without a description: {missing}"
    assert all(t["description"] for t in tables)
