"""Shared fixtures.

Most tests build pages without a ``type:``. The type check (prompt, or fail
with no terminal) is off for them by default; tests of the check itself are
marked ``@pytest.mark.type_check_on`` to keep the real default.
"""

from datetime import datetime, timezone

import pytest

from markdown_linker import settings


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "type_check_on: keep the real IGNORE_TYPE_CHECK default"
    )


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pages markdown_linker rewrites get ``date:`` = now; freeze it."""
    monkeypatch.setattr(
        "markdown_linker.main._now",
        lambda: datetime(2026, 12, 27, 15, 4, 5, 123000, tzinfo=timezone.utc),
    )


@pytest.fixture(autouse=True)
def type_check_off(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    if request.node.get_closest_marker("type_check_on"):
        return
    monkeypatch.setitem(settings.DEFAULTS, settings.IGNORE_TYPE_CHECK_KEY, True)
