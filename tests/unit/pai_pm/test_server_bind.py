"""Regression tests: the PAI PM Bun server must bind loopback by default."""

from __future__ import annotations

import re

import pytest
from tests.support.repo_paths import REPO_ROOT

SERVER_DIR = REPO_ROOT / "src" / "codomyrmex" / "pai_pm" / "server"
SERVER_TS = SERVER_DIR / "server.ts"
CONFIG_TS = SERVER_DIR / "config.ts"


@pytest.mark.unit
@pytest.mark.pai_pm
def test_server_passes_explicit_hostname_to_bun_serve() -> None:
    source = SERVER_TS.read_text(encoding="utf-8")
    serve_block = source.split("Bun.serve(", 1)[1]
    assert re.search(r"hostname:\s*HOST", serve_block)


@pytest.mark.unit
@pytest.mark.pai_pm
def test_config_host_defaults_to_loopback() -> None:
    source = CONFIG_TS.read_text(encoding="utf-8")
    assert re.search(
        r'export const HOST\s*=\s*process\.env\.PAI_PM_HOST\s*\|\|\s*"127\.0\.0\.1"',
        source,
    )
