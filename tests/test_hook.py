"""The pre-commit hook, run against real temporary git repositories."""

import subprocess
from pathlib import Path

import pytest

from markdown_linker.hook import main
from markdown_linker.sql import PageDB, SQLite

BETA_BACKLINK = "- [Alpha](/a.md)\n"


def page(uid: str, title: str, body: str = "") -> str:
    return (
        f"---\nid: {uid}\ntitle: {title}\ntags: t\n"
        f"backlink: true\nlock: false\n---\n{body}"
    )


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout


class Repo:
    def __init__(self, path: Path) -> None:
        self.path = path

    def write(self, rel: str, text: str) -> None:
        (self.path / rel).write_text(text, encoding="utf-8")

    def read(self, rel: str) -> str:
        return (self.path / rel).read_text(encoding="utf-8")

    def staged(self) -> set[str]:
        return set(git(self.path, "diff", "--cached", "--name-only").split())

    def unstaged(self) -> set[str]:
        return set(git(self.path, "diff", "--name-only").split())

    def tracked(self) -> list[dict]:
        db = self.path / ".git" / "backlinks.db"
        if not db.exists():
            return []
        with SQLite(db) as database:
            return PageDB(database).pull_md()

    def commit(self) -> None:
        git(self.path, "commit", "-q", "-m", "x")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repo:
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q")
    git(path, "config", "user.email", "t@example.com")
    git(path, "config", "user.name", "t")
    r = Repo(path)
    r.write(".markdown_linker", "SQLITE_DB_PATH: .git/backlinks.db\n")
    r.write("a.md", page("a", "Alpha", "See [Beta](/b.md).\n"))
    r.write("b.md", page("b", "Beta", "Just text.\n"))
    git(path, "add", "a.md", "b.md")
    monkeypatch.chdir(path)
    return r


def test_staged_link_adds_backlink_and_stages_target(repo: Repo) -> None:
    assert main([]) == 0
    assert repo.read("b.md").endswith(BETA_BACKLINK)
    assert repo.staged() == {"a.md", "b.md"}
    assert repo.unstaged() == set()


def test_deleted_page_is_cleaned_up(repo: Repo) -> None:
    main([])
    repo.commit()
    git(repo.path, "rm", "-q", "a.md")
    assert main([]) == 0
    assert "# Backlinks" not in repo.read("b.md")
    assert "b.md" in repo.staged()


def test_renamed_page_moves_backlink(repo: Repo) -> None:
    main([])
    repo.commit()
    git(repo.path, "mv", "a.md", "c.md")
    assert main([]) == 0
    assert repo.read("b.md").endswith("- [Alpha](/c.md)\n")
    assert "(/a.md)" not in repo.read("b.md")
    assert "b.md" in repo.staged()


def test_unstaged_edits_in_rewritten_page_abort(repo: Repo) -> None:
    edited = page("b", "Beta", "Just text.\nunstaged line\n")
    repo.write("b.md", edited)
    assert main([]) == 1
    assert repo.read("b.md") == edited
    assert repo.tracked() == []


def test_only_non_markdown_staged_is_a_no_op(repo: Repo) -> None:
    git(repo.path, "reset", "-q")
    repo.write("notes.txt", "hi")
    git(repo.path, "add", "notes.txt")
    assert main([]) == 0
    assert repo.tracked() == []


def test_duplicate_ids_abort(repo: Repo) -> None:
    repo.write("copy.md", page("a", "Copy"))
    git(repo.path, "add", "copy.md")
    assert main([]) == 2


def test_missing_dotfile_fails(repo: Repo) -> None:
    (repo.path / ".markdown_linker").unlink()
    assert main([]) == 1


def test_help_explains_setup(capsys: pytest.CaptureFixture) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "GIT PRE-COMMIT HOOK" in capsys.readouterr().out


def test_tag_case_from_dotfile(repo: Repo) -> None:
    repo.write(
        ".markdown_linker",
        "SQLITE_DB_PATH: .git/backlinks.db\nTAG_CASE: upper\n",
    )
    assert main([]) == 0
    assert "tags: T\n" in repo.read("a.md")
    assert repo.staged() == {"a.md", "b.md"}
    assert repo.unstaged() == set()


def test_mind_map_page_is_written_and_staged(repo: Repo) -> None:
    repo.write(
        ".markdown_linker",
        "SQLITE_DB_PATH: .git/backlinks.db\nMINDMAP_PAGE_LOC: mind-map.md\n",
    )
    assert main([]) == 0
    assert "markdown_linker_mind_map" in repo.read("mind-map.md")
    assert repo.staged() == {"a.md", "b.md", "mind-map.md"}


@pytest.mark.type_check_on
def test_untyped_page_blocks_commit_with_reason(
    repo: Repo, caplog: pytest.LogCaptureFixture
) -> None:
    assert main([]) == 3
    assert "run stopped, nothing was changed: 2 page(s) have no type" in (
        caplog.text
    )
    assert "/a.md" in caplog.text and "/b.md" in caplog.text
    assert "# Backlinks" not in repo.read("b.md")
    assert repo.unstaged() == set()


@pytest.mark.type_check_on
def test_default_type_setting_lets_commit_through(repo: Repo) -> None:
    repo.write(
        ".markdown_linker",
        "SQLITE_DB_PATH: .git/backlinks.db\nDEFAULT_TYPE: note\n",
    )
    assert main([]) == 0
    assert "type: note\n" in repo.read("a.md")
    assert "type: note\n" in repo.read("b.md")
    assert repo.staged() == {"a.md", "b.md"}


def test_tag_pages_are_staged_and_removed(repo: Repo) -> None:
    repo.write(
        ".markdown_linker",
        "SQLITE_DB_PATH: .git/backlinks.db\nTAG_PAGES_DIR: tags\n",
    )
    assert main([]) == 0
    assert {"tags/t.md"} <= repo.staged()
    repo.commit()
    repo.write("a.md", repo.read("a.md").replace("tags: t", "tags: u"))
    repo.write("b.md", repo.read("b.md").replace("tags: t", "tags: u"))
    git(repo.path, "add", "a.md", "b.md")
    assert main([]) == 0
    assert not (repo.path / "tags" / "t.md").exists()
    staged = git(repo.path, "diff", "--cached", "--name-status", "--no-renames")
    assert "D\ttags/t.md" in staged and "A\ttags/u.md" in staged
