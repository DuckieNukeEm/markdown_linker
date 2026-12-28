"""Shared fixtures.

Most tests build pages without a ``type:``; the type check (prompt, or fail
with no terminal) is off by default (TYPE_CHECK false), so they need
nothing. Tests of the check turn it on with ``@pytest.mark.type_check_on``.
"""

from datetime import datetime, timezone

import pytest

from markdown_linker import settings


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "type_check_on: TYPE_CHECK defaults to true"
    )


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pages markdown_linker rewrites get ``date:`` = now; freeze it."""
    monkeypatch.setattr(
        "markdown_linker.main._now",
        lambda: datetime(2026, 12, 27, 15, 4, 5, 123000, tzinfo=timezone.utc),
    )


@pytest.fixture(autouse=True)
def type_check_on(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    if request.node.get_closest_marker("type_check_on"):
        monkeypatch.setitem(settings.DEFAULTS, settings.TYPE_CHECK_KEY, True)
