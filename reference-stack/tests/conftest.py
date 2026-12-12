from __future__ import annotations

import pytest

from mcp_server import warehouse


@pytest.fixture(scope="session", autouse=True)
def build_exists() -> None:
    missing = [p for p in (warehouse.DB_PATH, warehouse.TARGET_DIR / "semantic_manifest.json") if not p.exists()]
    if missing:
        pytest.exit(f"run `dbt build --profiles-dir .` in reference-stack/dbt first; missing {missing}", returncode=2)
