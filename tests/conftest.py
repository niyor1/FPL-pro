"""Never write test runs to the real experiment ledger."""

import pytest

from src import tracking


@pytest.fixture(autouse=True)
def isolate_ledger(tmp_path, monkeypatch):
    monkeypatch.setattr(tracking, "DB", tmp_path / "history.sqlite3")
