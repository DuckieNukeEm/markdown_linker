"""Phase 3: ``init``, ``hook install`` (local and GitHub Action), and the
pre-commit framework entry."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from markdown_linker.install import HOOK_MARKER
from markdown_linker.main import cli

REPO_ROOT = Path(__file__).resolve().parents[1]


def page(uid: str, title: str, body: str = "") -> str:
    return (
        f"---\nid: {uid}\ntitle: {title}\ntags: t\n"
        f"backlink: true\nlock: false\n---\n{body}"
    )


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A git repo with a wiki in wiki/: /a.md links to /b.md."""
    path = tmp_path / "repo"
    (path / "wiki").mkdir(parents=True)
    git(path, "init", "-q")
    git(path, "config", "user.email", "t@example.com")
    git(path, "config", "user.name", "t")
    (path / "wiki" / "a.md").write_text(page("a", "Alpha", "[B](/b.md)\n"))
    (path / "wiki" / "b.md").write_text(page("b", "Beta", "Text.\n"))
    monkeypatch.chdir(path / "wiki")
    return path


def hook_file(repo: Path) -> Path:
    return repo / ".git" / "hooks" / "pre-commit"


def dotfile(repo: Path) -> dict:
    return yaml.safe_load((repo / ".markdown_linker").read_text())


# ---------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------


def test_init_writes_dotfile_hook_and_runs(repo: Path) -> None:
    assert cli(["init"]) == 0
    assert dotfile(repo) == {
        "SQLITE_DB_PATH": str(Path(".git") / "markdown_linker.db"),
        "ROOT_DIR": "wiki",
    }
    assert os.access(hook_file(repo), os.X_OK)
    assert HOOK_MARKER in hook_file(repo).read_text()
    assert (repo / ".git" / "markdown_linker.db").is_file()
    assert "- [Alpha](/a.md)" in (repo / "wiki" / "b.md").read_text()


def test_init_then_commit_runs_the_hook(repo: Path) -> None:
    assert cli(["init"]) == 0
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    (repo / "wiki" / "c.md").write_text(page("c", "Gamma", "[A](/a.md)\n"))
    git(repo, "add", "wiki/c.md")
    git(repo, "commit", "-q", "-m", "c")  # the installed hook runs here
    assert "- [Gamma](/c.md)" in (repo / "wiki" / "a.md").read_text()
    assert git(repo, "status", "--porcelain") == ""  # a.md was committed


def test_init_flags(repo: Path, tmp_path: Path) -> None:
    db = tmp_path / "elsewhere.db"
    args = ["init", "--root", ".", "--db", str(db), "--no-hook", "--no-run"]
    assert cli(args) == 0
    assert dotfile(repo) == {"SQLITE_DB_PATH": str(db), "ROOT_DIR": "wiki"}
    assert not hook_file(repo).exists()
    assert not db.exists()
    assert "Backlinks" not in (repo / "wiki" / "b.md").read_text()


def test_init_root_relative_to_cwd(repo: Path) -> None:
    os.chdir(repo)
    assert cli(["init", "--root", "wiki", "--no-hook", "--no-run"]) == 0
    assert dotfile(repo)["ROOT_DIR"] == "wiki"


def test_init_refuses_existing_dotfile_unless_forced(
    repo: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (repo / ".markdown_linker").write_text("SQLITE_DB_PATH: x.db\n")
    assert cli(["init", "--no-hook", "--no-run"]) == 1
    assert "--force" in caplog.text
    assert dotfile(repo) == {"SQLITE_DB_PATH": "x.db"}
    assert cli(["init", "--no-hook", "--no-run", "--force"]) == 0
    assert dotfile(repo)["SQLITE_DB_PATH"] == str(
        Path(".git") / "markdown_linker.db"
    )


def test_init_outside_git_skips_hook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    folder = tmp_path / "plain"
    folder.mkdir()
    (folder / "a.md").write_text(page("a", "Alpha", "[A](/a.md)\n"))
    monkeypatch.chdir(folder)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    assert cli(["init"]) == 0
    assert yaml.safe_load((folder / ".markdown_linker").read_text()) == {
        "SQLITE_DB_PATH": "markdown_linker.db",
        "ROOT_DIR": ".",
    }
    assert "not a git repository" in caplog.text
    assert (folder / "markdown_linker.db").is_file()


def test_init_returns_the_run_exit_code(repo: Path) -> None:
    (repo / "wiki" / "c.md").write_text(page("a", "Dup"))  # same id as a.md
    assert cli(["init"]) == 2
    assert (repo / ".markdown_linker").is_file()  # setup kept, fix and rerun


# ---------------------------------------------------------------------------
# hook install
# ---------------------------------------------------------------------------


def test_hook_install_writes_hook_that_runs_this_python(repo: Path) -> None:
    assert cli(["hook", "install"]) == 0
    text = hook_file(repo).read_text()
    assert text.startswith("#!/bin/sh\n")
    assert f'"{sys.executable}" -m markdown_linker.hook' in text


def test_hook_install_refuses_foreign_hook_unless_forced(
    repo: Path, caplog: pytest.LogCaptureFixture
) -> None:
    hook_file(repo).parent.mkdir(parents=True, exist_ok=True)
    hook_file(repo).write_text("#!/bin/sh\necho mine\n")
    assert cli(["hook", "install"]) == 1
    assert "--force" in caplog.text
    assert hook_file(repo).read_text() == "#!/bin/sh\necho mine\n"
    assert cli(["hook", "install", "--force"]) == 0
    assert HOOK_MARKER in hook_file(repo).read_text()


def test_hook_install_replaces_its_own_hook(repo: Path) -> None:
    assert cli(["hook", "install"]) == 0
    hook_file(repo).write_text(f"#!/bin/sh\n# {HOOK_MARKER}\nold\n")
    assert cli(["hook", "install"]) == 0
    assert "old" not in hook_file(repo).read_text()


def test_hook_install_follows_core_hooks_path(repo: Path) -> None:
    git(repo, "config", "core.hooksPath", "githooks")
    assert cli(["hook", "install"]) == 0
    assert HOOK_MARKER in (repo / "githooks" / "pre-commit").read_text()


def test_hook_install_outside_git_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    assert cli(["hook", "install"]) == 1


def test_hook_needs_an_action(capsys) -> None:
    with pytest.raises(SystemExit):
        cli(["hook"])


def test_hook_module_runs_as_script(repo: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "markdown_linker.hook", "-h"],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
    )
    assert result.returncode == 0
    assert "markdown_linker-hook" in result.stdout


# ---------------------------------------------------------------------------
# GitHub Action
# ---------------------------------------------------------------------------


def action_file(repo: Path) -> Path:
    return repo / ".github" / "workflows" / "markdown_linker.yml"


def test_github_action_is_written_at_repo_root(repo: Path) -> None:
    assert cli(["hook", "install", "--github-action"]) == 0
    workflow = yaml.safe_load(action_file(repo).read_text())
    steps = workflow["jobs"]["link"]["steps"]
    runs = "\n".join(step.get("run", "") for step in steps)
    assert "markdown_linker --validate-database --db" in runs
    assert "git push" in runs
    assert workflow["jobs"]["link"]["permissions"] == {"contents": "write"}
    assert not hook_file(repo).exists()  # the local hook is separate


def test_github_action_refuses_to_overwrite(repo: Path) -> None:
    action_file(repo).parent.mkdir(parents=True)
    action_file(repo).write_text("mine\n")
    assert cli(["hook", "install", "--github-action"]) == 1
    assert action_file(repo).read_text() == "mine\n"
    assert cli(["hook", "install", "--github-action", "--force"]) == 0
    assert "markdown_linker" in action_file(repo).read_text()


def test_github_action_steps_run_on_a_wiki(repo: Path) -> None:
    """Run the workflow's markdown_linker step as written, on a temp DB."""
    cli(["init", "--no-hook", "--no-run"])
    os.chdir(repo)
    cli(["hook", "install", "--github-action"])
    workflow = yaml.safe_load(action_file(repo).read_text())
    step = next(
        s
        for s in workflow["jobs"]["link"]["steps"]
        if "--validate-database" in s.get("run", "")
    )
    bin_dir = Path(sys.executable).parent
    env = {
        **os.environ,
        "RUNNER_TEMP": str(repo.parent),
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
    }
    subprocess.run(["sh", "-c", step["run"]], cwd=repo, env=env, check=True)
    assert "- [Alpha](/a.md)" in (repo / "wiki" / "b.md").read_text()
    assert not (repo / ".git" / "markdown_linker.db").exists()


# ---------------------------------------------------------------------------
# pre-commit framework
# ---------------------------------------------------------------------------


def test_pre_commit_hooks_yaml_points_at_the_hook() -> None:
    hooks = yaml.safe_load((REPO_ROOT / ".pre-commit-hooks.yaml").read_text())
    (hook,) = hooks
    assert hook["id"] == "markdown-linker"
    assert hook["entry"] == "markdown_linker-hook"
    assert hook["language"] == "python"
    assert hook["pass_filenames"] is False
    assert hook["always_run"] is True and "files" not in hook
