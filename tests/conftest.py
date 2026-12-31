"""Shared fixtures.

Most tests build pages without a ``type:``; the type check (prompt, or fail
with no terminal) is off by default (TYPE_CHECK false), so they need
nothing. Tests of the check turn it on with ``@pytest.mark.type_check_on``.
"""

from datetime import datetime, timezone

import pytest

from markdown_linker.config import settings


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "type_check_on: TYPE_CHECK defaults to true"
    )


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pages markdown_linker rewrites get ``date:`` = now; freeze it."""
    monkeypatch.setattr(
        "markdown_linker.pipeline.run._now",
        lambda: datetime(2026, 12, 27, 15, 4, 5, 123000, tzinfo=timezone.utc),
    )


@pytest.fixture(autouse=True)
def type_check_on(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    if request.node.get_closest_marker("type_check_on"):
        monkeypatch.setitem(settings.DEFAULTS, settings.TYPE_CHECK_KEY, True)


def md_page(uid: str, title: str, body: str = "", extra: str = "") -> str:
    """A page with the front matter markdown_linker requires."""
    return (
        f"---\nid: {uid}\ntitle: {title}\n{extra}"
        f"backlink: true\nlock: false\n---\n{body}"
    )


@pytest.fixture
def site(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """cwd tmp_path; .markdown_linker -> wiki.db with ROOT_DIR wiki/.
    ``site(settings)`` appends settings lines and returns the wiki root."""
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "wiki"
    root.mkdir()

    def make(settings: str = ""):
        (tmp_path / ".markdown_linker").write_text(
            "SQLITE_DB_PATH: wiki.db\nROOT_DIR: wiki\n" + settings
        )
        return root

    return make
