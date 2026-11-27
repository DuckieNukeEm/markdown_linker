"""mdpage new: the page template, file naming, and the CLI."""

import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from backlinks.main import RunOptions, run
from mdpage.cli import main
from mdpage.new import NewPageError, render_page, slugify, target_path

NOW = datetime(2026, 11, 27, 17, 0, 0, 123456, tzinfo=timezone.utc)
ID = "4b349cb446a54019842c3a15b3d8a89e"

# Built line by line: "description: " and "* " end in a space (the Wiki.js
# form), which editors would strip from a triple-quoted string.
FRONT = "\n".join(
    [
        "---",
        "title: {title}",
        "description: ",
        "published: true",
        "date: 2026-11-27T17:00:00.123Z",
        "tags: {tags}",
        "editor: markdown",
        "dateCreated: 2026-11-27T17:00:00.123Z",
        "id: 4b349cb446a54019842c3a15b3d8a89e",
        "backlink: true",
        "lock: false",
        "type: {type}",
        "---",
        "",
        "",
    ]
)

QUOTE_BODY = (
    "# Luck in Life\n\n> Quote\n\n<citation class=AMA>Citation</citation>\n"
)

RECIPE_BODY = "\n".join(
    [
        "# Cacio e Pepe",
        "",
        "Short description.",
        "",
        "* Servings:",
        "* Time:",
        "",
        "## Ingredients",
        "",
        "* ",
        "",
        "## Instructions",
        "",
        "#### Step 1",
        "* ",
        "",
        "## Notes",
        "",
        "## Links",
        "[Source]()",
        "",
    ]
)


def page(**kw) -> str:
    args = dict(
        title=None,
        tags=(),
        page_type=None,
        lock=False,
        backlink=True,
        citation="AMA",
        now=NOW,
        page_id=ID,
    )
    args.update(kw)
    return render_page(**args)


def front(text: str) -> str:
    return text.split("\n---\n", 1)[0]


# ---------------------------------------------------------------------------
# render_page
# ---------------------------------------------------------------------------


def test_quote_page_exactly() -> None:
    text = page(
        title="Luck in Life", tags=("writing", "luck"), page_type="quote"
    )
    expected = FRONT.format(
        title="Luck in Life", tags="writing, luck", type="quote"
    )
    assert text == expected + QUOTE_BODY


def test_recipe_page_exactly() -> None:
    text = page(
        title="Cacio e Pepe", tags=("recipe", "pasta"), page_type="recipe"
    )
    expected = FRONT.format(
        title="Cacio e Pepe", tags="recipe, pasta", type="recipe"
    )
    assert text == expected + RECIPE_BODY


@pytest.mark.parametrize("page_type", [None, "note", "book", "howto"])
def test_other_types_get_the_heading_only(page_type) -> None:
    assert page(title="X", page_type=page_type).endswith("---\n\n# X\n")


@pytest.mark.parametrize("page_type", [None, "note", "quote", "recipe"])
def test_no_title_gives_header_placeholder(page_type) -> None:
    text = page(page_type=page_type)
    assert "\ntitle: \n" in text
    assert text.split("---\n\n", 1)[1].startswith("# Header\n")


def test_front_matter_is_identical_across_types_apart_from_type() -> None:
    fronts = {
        t: front(page(title="Same", page_type=t)).replace(
            f"type: {t}", "type: "
        )
        for t in ("note", "quote", "recipe", "book")
    }
    assert len(set(fronts.values())) == 1
    assert front(page(title="Same")) == next(iter(fronts.values()))


def test_empty_type_and_tags_are_blank_lines() -> None:
    text = page(title="T")
    assert "\ntype: \n" in text and "\ntags: \n" in text


def test_colon_title_is_quoted_and_header_is_not() -> None:
    text = page(title="Chapter 1: SVD")
    assert "\ntitle: 'Chapter 1: SVD'\n" in text
    assert text.endswith("\n# Chapter 1: SVD\n")


def test_lock_and_backlink_flags() -> None:
    text = page(title="T", lock=True, backlink=False)
    assert "\nbacklink: false\nlock: true\n" in text


def test_citation_style() -> None:
    assert "<citation class=APA>" in page(
        title="T", page_type="quote", citation="APA"
    )


# ---------------------------------------------------------------------------
# naming
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "title, slug",
    [
        ("Luck in Life", "luck_in_life"),
        (
            "Question's don't validate results",
            "questions_dont_validate_results",
        ),
        ("  Chapter 1: SVD -- notes!  ", "chapter_1_svd_notes"),
        ("Café ✓ ok", "café_ok"),
    ],
)
def test_slugify(title: str, slug: str) -> None:
    assert slugify(title) == slug


def test_target_path_file_and_folder(tmp_path: Path) -> None:
    assert target_path(tmp_path / "x.md", None) == tmp_path / "x.md"
    assert target_path(tmp_path, "Luck in Life") == tmp_path / "luck_in_life.md"


def test_target_path_folder_needs_title(tmp_path: Path) -> None:
    with pytest.raises(NewPageError, match="--title"):
        target_path(tmp_path, None)


def test_target_path_underscores_only_new_folders(tmp_path: Path) -> None:
    (tmp_path / "Old Folder").mkdir()
    path = target_path(tmp_path / "Old Folder" / "New Folder", "A b")
    assert path == tmp_path / "Old Folder" / "New_Folder" / "a_b.md"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def test_cli_writes_page_and_prints_path(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    folder = tmp_path / "Book Notes"
    code = main(
        [
            "new",
            str(folder),
            "--title",
            "Luck in Life",
            "--tags",
            "writing,",
            "luck",
            "--type",
            "Quote",
        ]
    )
    assert code == 0
    path = tmp_path / "Book_Notes" / "luck_in_life.md"
    assert capsys.readouterr().out == f"{path}\n"
    text = path.read_text(encoding="utf-8")
    assert "\ntags: writing, luck\n" in text and "\ntype: quote\n" in text
    assert re.search(r"\ndate: \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z\n", text)
    assert text.endswith(QUOTE_BODY)


def test_cli_refuses_existing_file_unless_forced(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    target = tmp_path / "a.md"
    target.write_text("mine\n", encoding="utf-8")
    assert main(["new", str(target)]) == 1
    assert "already exists" in capsys.readouterr().err
    assert target.read_text(encoding="utf-8") == "mine\n"
    assert main(["new", str(target), "--force"]) == 0
    assert target.read_text(encoding="utf-8").startswith("---\n")


def test_cli_bad_type_lists_allowed(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    assert main(["new", str(tmp_path / "a.md"), "--type", "essay"]) == 1
    err = capsys.readouterr().err
    assert "essay" in err and "note, quote, book" in err
    assert not (tmp_path / "a.md").exists()


def test_cli_accepts_custom_type_from_dotfile(tmp_path: Path) -> None:
    (tmp_path / ".backlinks").write_text(
        "SQLITE_DB_PATH: x.db\nPAGE_TYPES: [note, essay]\n", encoding="utf-8"
    )
    assert main(["new", str(tmp_path / "a.md"), "--type", "essay"]) == 0
    assert "\ntype: essay\n" in (tmp_path / "a.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "args, message",
    [
        (
            ["--type", "note", "--citation", "APA"],
            "only applies to --type quote",
        ),
        (["--citation", "APA"], "only applies to --type quote"),
        (["--type", "quote", "--citation", "A B"], "letters only"),
        (["--type", "quote", "--citation", 'x"y'], "letters only"),
    ],
)
def test_cli_citation_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture, args: list, message: str
) -> None:
    assert main(["new", str(tmp_path / "a.md"), *args]) == 1
    assert message in capsys.readouterr().err
    assert not (tmp_path / "a.md").exists()


def test_cli_citation_is_uppercased(tmp_path: Path) -> None:
    main(
        ["new", str(tmp_path / "a.md"), "--type", "quote", "--citation", "apa"]
    )
    assert "class=APA>" in (tmp_path / "a.md").read_text(encoding="utf-8")


def test_cli_folder_without_title(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    assert main(["new", str(tmp_path / "notes")]) == 1
    assert "--title" in capsys.readouterr().err
    assert not (tmp_path / "notes").exists()


def test_two_pages_in_the_same_second_get_different_ids(tmp_path: Path) -> None:
    main(["new", str(tmp_path / "a.md")])
    main(["new", str(tmp_path / "b.md")])
    ids = {
        re.search(r"\nid: (\w+)\n", (tmp_path / n).read_text()).group(1)
        for n in ("a.md", "b.md")
    }
    assert len(ids) == 2


def test_new_pages_are_already_in_backlinks_format(tmp_path: Path) -> None:
    wiki = tmp_path / "wiki"
    main(["new", str(wiki), "--title", "Alpha", "--type", "note"])
    main(["new", str(wiki), "--title", "Beta", "--type", "note"])
    alpha = wiki / "alpha.md"
    alpha.write_text(alpha.read_text() + "\nSee [Beta](/beta.md).\n")
    before = {p.name: p.read_text() for p in wiki.glob("*.md")}
    changed = run(str(wiki), str(tmp_path / "w.db"), RunOptions())
    assert changed == ["/beta.md"]
    after = (wiki / "beta.md").read_text()
    assert after == before["beta.md"].rstrip("\n") + (
        "\n\n# Backlinks\n\n- [Alpha](/alpha.md)\n"
    )
    assert (wiki / "alpha.md").read_text() == before["alpha.md"]
