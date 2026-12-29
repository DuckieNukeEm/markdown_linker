"""Link resolution: relative, extension-less, Wiki.js locale, wikilinks and
reference-style links are found, resolved, backlinked and moved."""

import logging
from pathlib import Path

import pytest

from markdown_linker.main import RunOptions, cli, run
from markdown_linker.markdown import link_finder
from markdown_linker.sql import PageDB, SQLite
from markdown_linker.utils.paths import LinkIndex, build_index, resolve_link


def page(uid: str, title: str, body: str = "") -> str:
    return (
        f"---\nid: {uid}\ntitle: {title}\nbacklink: true\nlock: false\n---\n"
        f"{body}"
    )


# ---------------------------------------------------------------------------
# parsing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("[[Beta]]", {"[[Beta]]": "Beta"}),
        ("[[Beta|the b page]]", {"[[Beta]]": "the b page"}),
        ("[[Beta#Part two]]", {"[[Beta#Part two]]": "Beta"}),
        ("[[notes/beta|B]]", {"[[notes/beta]]": "B"}),
        ("`[[Beta]]` and\n```\n[[Gamma]]\n```\n", {}),
    ],
)
def test_link_finder_reads_wikilinks(text: str, expected: dict) -> None:
    assert link_finder(text) == expected


def test_leading_code_span_does_not_hide_later_links() -> None:
    text = "  ```[fake](/f.md)``` [real](/r.md)\r\n[[Beta]]\r\n"
    assert link_finder(text) == {"/r.md": "real", "[[Beta]]": "Beta"}


def test_mismatched_backtick_runs_leave_links_visible() -> None:
    assert link_finder("````[real](/r.md)```") == {"/r.md": "real"}


def test_tilde_fence_can_have_backticks_in_its_info_string() -> None:
    text = "~~~md `example`\n[[Hidden]]\n~~~\n[[Beta]]"
    assert link_finder(text) == {"[[Beta]]": "Beta"}


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_link_finder_reads_reference_links_in_all_three_forms(
    newline: str,
) -> None:
    text = (
        "See [the beta][b], [Gamma][] and [Delta].\n"
        "Not a link: [nothing], [x] - [ ] task.\n\n"
        "[B]: /beta.md 'tip'\n"
        "[gamma]: <gam ma.md>\n"
        "[delta]: ../delta.md\n"
    ).replace("\n", newline)
    assert link_finder(text) == {
        "/beta.md": "the beta",
        "gam ma.md": "Gamma",
        "../delta.md": "Delta",
    }


def test_link_finder_ignores_reference_definitions_in_code() -> None:
    text = "[A][a]\n\n```\n[a]: /code.md\n```\n"
    assert link_finder(text) == {}


def test_inline_and_wikilinks_are_not_read_as_shortcut_references() -> None:
    text = "[x](/a.md) [[x]]\n\n[x]: /ref.md\n"
    assert link_finder(text) == {"/a.md": "x", "[[x]]": "x"}


# ---------------------------------------------------------------------------
# resolving
# ---------------------------------------------------------------------------


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    for path in (
        "alpha.md",
        "notes/beta.md",
        "notes/sub/gamma.md",
        "Same.md",
        "other/same.md",
        "img/pic.png",
    ):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("x")
    return tmp_path


@pytest.mark.parametrize(
    ("raw", "page_path", "expected"),
    [
        ("/notes/beta.md", "/alpha.md", "/notes/beta.md"),
        ("beta.md", "/notes/x.md", "/notes/beta.md"),
        ("./beta.md#top", "/notes/x.md", "/notes/beta.md#top"),
        ("../beta.md", "/notes/sub/gamma.md", "/notes/beta.md"),
        ("sub/gamma.md", "/notes/beta.md", "/notes/sub/gamma.md"),
        ("/notes/beta", "/alpha.md", "/notes/beta.md"),
        ("beta", "/notes/x.md", "/notes/beta.md"),
        ("/en/notes/beta", "/alpha.md", "/notes/beta.md"),
        ("/en/notes/beta.md?x=1", "/alpha.md", "/notes/beta.md?x=1"),
        # root-relative without '/': still found (older wikis wrote these)
        ("notes/beta.md", "/notes/sub/gamma.md", "/notes/beta.md"),
        # not ours: left exactly as written
        ("https://x.org/a.md", "/alpha.md", "https://x.org/a.md"),
        ("#anchor", "/alpha.md", "#anchor"),
        ("missing.md", "/notes/x.md", "missing.md"),
        ("/missing", "/alpha.md", "/missing"),
    ],
)
def test_resolve_link_paths(
    tree: Path, raw: str, page_path: str, expected: str
) -> None:
    assert resolve_link(raw, page_path, tree, build_index(tree)) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("[[beta]]", "/notes/beta.md"),
        ("[[BETA#Part two]]", "/notes/beta.md#Part two"),
        ("[[notes/sub/gamma]]", "/notes/sub/gamma.md"),
        ("[[pic.png]]", "/img/pic.png"),
        ("[[The Gamma Page]]", "/notes/sub/gamma.md"),  # by title
        ("[[nobody]]", "[[nobody]]"),
    ],
)
def test_resolve_wikilinks(tree: Path, raw: str, expected: str) -> None:
    index = build_index(tree, {"/notes/sub/gamma.md": "The Gamma Page"})
    assert resolve_link(raw, "/alpha.md", tree, index) == expected


def test_ambiguous_wikilink_stays_broken_with_a_warning(
    tree: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        got = resolve_link("[[same]]", "/alpha.md", tree, build_index(tree))
    assert got == "[[same]]"
    assert "ambiguous" in caplog.text and "/Same.md" in caplog.text


def test_resolve_link_without_index_builds_one(tree: Path) -> None:
    assert resolve_link("[[beta]]", "/alpha.md", tree) == "/notes/beta.md"
    assert isinstance(build_index(tree), LinkIndex)


# ---------------------------------------------------------------------------
# a run backlinks every form
# ---------------------------------------------------------------------------


@pytest.fixture
def wiki(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "wiki"
    (root / "notes").mkdir(parents=True)
    (root / "notes" / "beta.md").write_text(page("b", "Beta", "Body.\n"))
    (root / "notes" / "gamma.md").write_text(page("g", "Gamma", "Body.\n"))
    (root / "notes" / "rel.md").write_text(
        page("r", "Rel", "[B](beta.md) and [G](gamma)\n")
    )
    (root / "wiki_style.md").write_text(
        page("w", "Wiki", "[B](/en/notes/beta) [[gamma|G]]\n")
    )
    (root / "ref.md").write_text(
        page("f", "Ref", "[the beta][b]\n\n[b]: notes/beta.md\n")
    )
    (tmp_path / ".markdown_linker").write_text(
        "SQLITE_DB_PATH: wiki.db\nROOT_DIR: wiki\n"
    )
    return root


def _run(root: Path) -> None:
    run(
        str(root),
        str(root.parent / "wiki.db"),
        RunOptions(),
    )


def backlinks_of(path: Path) -> list[str]:
    text = path.read_text()
    section = text.split("# Backlinks\n\n", 1)[1] if "# Back" in text else ""
    return [line for line in section.splitlines() if line]


def test_every_link_form_produces_a_backlink(wiki: Path) -> None:
    _run(wiki)
    assert backlinks_of(wiki / "notes" / "beta.md") == [
        "- [Ref](/ref.md)",
        "- [Rel](/notes/rel.md)",
        "- [Wiki](/wiki_style.md)",
    ]
    assert backlinks_of(wiki / "notes" / "gamma.md") == [
        "- [Rel](/notes/rel.md)",
        "- [Wiki](/wiki_style.md)",
    ]


def test_links_are_stored_resolved_and_valid(wiki: Path) -> None:
    _run(wiki)
    with SQLite(wiki.parent / "wiki.db") as database:
        rows = PageDB(database).db.sql(
            "select source_to_target_link, status from linkage"
            " where is_backlink = 0 order by 1"
        )
    assert {(r["source_to_target_link"], r["status"]) for r in rows} == {
        ("/notes/beta.md", "Valid"),
        ("/notes/gamma.md", "Valid"),
    }


def test_leading_code_span_preserves_backlinks_on_rerun(wiki: Path) -> None:
    beta = wiki / "notes" / "beta.md"
    body = "```[[Example]]```\n\n[Gamma](gamma.md)\n"
    beta.write_text(page("b", "Beta", body))

    _run(wiki)
    before = beta.read_text()
    _run(wiki)

    assert beta.read_text() == before
    assert before.count("# Backlinks\n") == 1
    assert body in before
    assert "- [Beta](/notes/beta.md)" in backlinks_of(wiki / "notes/gamma.md")


def test_a_second_run_changes_nothing(wiki: Path) -> None:
    _run(wiki)
    before = {p: p.read_text() for p in wiki.rglob("*.md")}
    _run(wiki)
    assert {p: p.read_text() for p in wiki.rglob("*.md")} == before


# ---------------------------------------------------------------------------
# move keeps each link's form
# ---------------------------------------------------------------------------


def test_move_rewrites_every_form_and_keeps_it(wiki: Path) -> None:
    _run(wiki)
    assert cli(["move", "/notes/beta.md", "/notes/deep/beta2.md", "-q"]) == 0
    assert "[B](deep/beta2.md)" in (wiki / "notes" / "rel.md").read_text()
    wiki_style = (wiki / "wiki_style.md").read_text()
    assert "[B](/en/notes/deep/beta2)" in wiki_style
    assert "[[gamma|G]]" in wiki_style  # not the moved page: untouched
    assert "[b]: notes/deep/beta2.md" in (wiki / "ref.md").read_text()
    moved = wiki / "notes" / "deep" / "beta2.md"
    assert backlinks_of(moved) == [
        "- [Ref](/ref.md)",
        "- [Rel](/notes/rel.md)",
        "- [Wiki](/wiki_style.md)",
    ]


def test_move_renames_wikilink_stems(wiki: Path) -> None:
    _run(wiki)
    assert cli(["move", "/notes/gamma.md", "/g2.md", "-q"]) == 0
    assert "[[g2|G]]" in (wiki / "wiki_style.md").read_text()
    assert "[G](../g2)" in (wiki / "notes" / "rel.md").read_text()


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("[[The Gamma]]", "[[The Gamma]]"),  # by title: still resolves
        ("[[gamma.md]]", "[[g2.md]]"),
        ("[[notes/gamma]]", "[[g2]]"),
        ("[t](</notes/gamma.md>)", "[t](</g2.md>)"),
        ("[t](/notes/gamma.md#x)", "[t](/g2.md#x)"),
    ],
)
def test_move_keeps_wikilink_and_inline_forms(
    wiki: Path, written: str, expected: str
) -> None:
    (wiki / "notes" / "gamma.md").write_text(page("g", "The Gamma", "x\n"))
    (wiki / "w2.md").write_text(page("w2", "W2", written + "\n"))
    _run(wiki)
    assert cli(["move", "/notes/gamma.md", "/g2.md", "-q"]) == 0
    assert expected in (wiki / "w2.md").read_text()


def test_move_uses_a_path_when_the_new_stem_is_taken(wiki: Path) -> None:
    (wiki / "other").mkdir()
    (wiki / "other" / "g2.md").write_text(page("o", "Other", "x\n"))
    _run(wiki)
    assert cli(["move", "/notes/gamma.md", "/new/g2.md", "-q"]) == 0
    assert "[[new/g2|G]]" in (wiki / "wiki_style.md").read_text()


def test_move_keeps_a_real_folder_named_like_a_locale(wiki: Path) -> None:
    (wiki / "en").mkdir()
    (wiki / "en" / "page.md").write_text(page("e", "En", "x\n"))
    (wiki / "lnk.md").write_text(page("l", "L", "[E](/en/page)\n"))
    _run(wiki)
    assert cli(["move", "/en/page.md", "/en2.md", "-q"]) == 0
    assert "[E](/en2)" in (wiki / "lnk.md").read_text()
