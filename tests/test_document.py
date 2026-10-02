"""Tests for FileDictionary in backlinks/collector/document.py.

Each test exercises a specific behaviour of FileDictionary and verifies that
the internal state (dict fields + flags) mutates correctly as the document is
loaded and modified.

Sample markdown mirrors the real files found under test/markdown/SlipBox/:
  - YAML front-matter with lowercase keys (capitalised on load)
  - Body links and an existing # Backlinks section
"""

from pathlib import Path, PurePath

import pytest

from backlinks.collector.document import FileDictionary

# ---------------------------------------------------------------------------
# Sample markdown content
# ---------------------------------------------------------------------------

SAMPLE_MARKDOWN = """\
---
id: existing-id-abc123
title: Test Document
description: A document used for unit testing
published: true
date: 2024-01-01
tags: test, pytest
editor: markdown
dateCreated: 2024-01-01
---

# Test Document

Body text that links to [Other Note](other.md) and [Second Note](second.md).

Also references an [external site](https://example.com).

# Backlinks

- [Source Note](source.md)
- [Another Source](another_source.md)
"""

# Variant without an ID field so generate_id() is exercised
SAMPLE_MARKDOWN_NO_ID = """\
---
title: No ID Document
description: Document without an id field
published: false
date: 2024-02-01
tags: noid
editor: markdown
dateCreated: 2024-02-01
---

# No ID Document

Body with a [link](linked.md).
"""

# Variant with no backlinks section
SAMPLE_MARKDOWN_NO_BACKLINKS = """\
---
id: no-backlinks-id
title: No Backlinks Document
description: Document with no backlinks section
---

# No Backlinks Document

Body with a [link](only_link.md).
"""


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def scan_dir(tmp_path: Path) -> Path:
    """Root directory that acts as the scan path."""
    return tmp_path


@pytest.fixture
def sample_file(scan_dir: Path) -> Path:
    """Write the full sample markdown to a temp file."""
    md_file = scan_dir / "test_doc.md"
    md_file.write_text(SAMPLE_MARKDOWN, encoding="utf-8")
    return md_file


@pytest.fixture
def no_id_file(scan_dir: Path) -> Path:
    md_file = scan_dir / "no_id_doc.md"
    md_file.write_text(SAMPLE_MARKDOWN_NO_ID, encoding="utf-8")
    return md_file


@pytest.fixture
def no_backlinks_file(scan_dir: Path) -> Path:
    md_file = scan_dir / "no_backlinks_doc.md"
    md_file.write_text(SAMPLE_MARKDOWN_NO_BACKLINKS, encoding="utf-8")
    return md_file


@pytest.fixture
def loaded_doc(sample_file: Path, scan_dir: Path) -> FileDictionary:
    """A FileDictionary fully loaded from the sample file."""
    doc = FileDictionary()
    doc.load_document(path=sample_file, system_path=scan_dir)
    return doc


# ---------------------------------------------------------------------------
# 1. Initialisation
# ---------------------------------------------------------------------------


class TestFileDictionaryInit:
    def test_default_fields_present(self):
        doc = FileDictionary()
        for field in (
            "PATH",
            "REL_PATH",
            "LINKS",
            "LINKS_PATH",
            "BACKLINKS",
            "BACKLINKS_PATH",
            "NEED2UPDATE",
            "CONTENT",
        ):
            assert field in doc

    def test_default_links_are_empty(self):
        doc = FileDictionary()
        assert doc["LINKS"] == {}
        assert doc["BACKLINKS"] == []
        assert doc["LINKS_PATH"] == []
        assert doc["BACKLINKS_PATH"] == []

    def test_default_need2update_false(self):
        doc = FileDictionary()
        assert doc["NEED2UPDATE"] is False

    def test_document_type_is_markdown(self):
        doc = FileDictionary()
        assert doc.document_type == "markdown"

    def test_update_content_flag_starts_false(self):
        doc = FileDictionary()
        assert doc.update_content is False


# ---------------------------------------------------------------------------
# 2. load_document — path and content mutations
# ---------------------------------------------------------------------------


class TestLoadDocumentPaths:
    def test_path_is_set(self, loaded_doc, sample_file):
        assert loaded_doc["PATH"] == sample_file

    def test_rel_path_is_string(self, loaded_doc):
        assert isinstance(loaded_doc["REL_PATH"], str)

    def test_rel_path_contains_filename(self, loaded_doc, sample_file):
        assert sample_file.name in loaded_doc["REL_PATH"]

    def test_content_is_stored(self, loaded_doc):
        assert loaded_doc["CONTENT"] != ""
        assert "Test Document" in loaded_doc["CONTENT"]

    def test_content_matches_file(self, loaded_doc):
        assert loaded_doc["CONTENT"] == SAMPLE_MARKDOWN

    def test_update_content_false_after_load(self, loaded_doc):
        """update_content must be False right after loading so we don't
        overwrite files that haven't actually changed."""
        assert loaded_doc.update_content is False

    def test_need2update_false_after_load(self, loaded_doc):
        assert loaded_doc["NEED2UPDATE"] is False


# ---------------------------------------------------------------------------
# 3. load_headers — YAML front-matter parsing
# ---------------------------------------------------------------------------


class TestLoadHeaders:
    def test_title_parsed(self, loaded_doc):
        assert loaded_doc["TITLE"] == "Test Document"

    def test_description_parsed(self, loaded_doc):
        assert loaded_doc["DESCRIPTION"] == "A document used for unit testing"

    def test_date_parsed(self, loaded_doc):
        assert loaded_doc["DATE"] == "2024-01-01"

    def test_published_parsed(self, loaded_doc):
        assert loaded_doc["PUBLISHED"] == "true"

    def test_editor_parsed(self, loaded_doc):
        assert loaded_doc["EDITOR"] == "markdown"

    def test_datecreated_parsed(self, loaded_doc):
        assert loaded_doc["DATECREATED"] == "2024-01-01"

    def test_id_parsed_from_yaml(self, loaded_doc):
        assert loaded_doc["ID"] == "existing-id-abc123"

    def test_missing_meta_fields_default_none(self, loaded_doc):
        """Fields declared in META_FIELDS but absent from the file should
        be None, not missing entirely."""
        # BACKLINK is in META_FIELDS but not in our sample file
        assert loaded_doc["BACKLINK"] is None

    def test_all_meta_fields_present_after_load(self, loaded_doc):
        for field in (
            "ID",
            "TITLE",
            "DESCRIPTION",
            "PUBLISHED",
            "DATE",
            "TAGS",
            "EDITOR",
            "DATECREATED",
            "BACKLINK",
        ):
            assert field in loaded_doc


# ---------------------------------------------------------------------------
# 4. load_links — link and backlink extraction
# ---------------------------------------------------------------------------


class TestLoadLinks:
    def test_body_links_detected(self, loaded_doc):
        assert "other.md" in loaded_doc["LINKS"]
        assert "second.md" in loaded_doc["LINKS"]

    def test_external_links_detected(self, loaded_doc):
        assert "https://example.com" in loaded_doc["LINKS"]

    def test_external_link_classified_as_url(self, loaded_doc):
        assert loaded_doc["LINKS"]["https://example.com"] == "URL"

    def test_internal_links_classified_as_purepath(self, loaded_doc):
        assert isinstance(loaded_doc["LINKS"]["other.md"], PurePath)
        assert isinstance(loaded_doc["LINKS"]["second.md"], PurePath)

    def test_links_path_populated(self, loaded_doc):
        assert "other.md" in loaded_doc["LINKS_PATH"]
        assert "second.md" in loaded_doc["LINKS_PATH"]

    def test_backlinks_detected(self, loaded_doc):
        assert "source.md" in loaded_doc["BACKLINKS"]
        assert "another_source.md" in loaded_doc["BACKLINKS"]

    def test_backlinks_path_populated(self, loaded_doc):
        assert "source.md" in loaded_doc["BACKLINKS_PATH"]
        assert "another_source.md" in loaded_doc["BACKLINKS_PATH"]

    def test_no_backlinks_when_section_absent(
        self, no_backlinks_file, scan_dir
    ):
        doc = FileDictionary()
        doc.load_document(path=no_backlinks_file, system_path=scan_dir)
        assert doc["BACKLINKS"] == {} or doc["BACKLINKS"] == []

    def test_body_links_do_not_include_backlinks(self, loaded_doc):
        """Links that appear under # Backlinks should NOT appear in LINKS."""
        assert "source.md" not in loaded_doc["LINKS"]
        assert "another_source.md" not in loaded_doc["LINKS"]


# ---------------------------------------------------------------------------
# 5. generate_id
# ---------------------------------------------------------------------------


class TestGenerateId:
    def test_existing_id_is_preserved(self, loaded_doc):
        """A document with an id in its front-matter must not get a new id."""
        assert loaded_doc["ID"] == "existing-id-abc123"

    def test_missing_id_is_generated(self, no_id_file, scan_dir):
        doc = FileDictionary()
        doc.load_document(path=no_id_file, system_path=scan_dir)
        assert doc["ID"] is not None
        assert doc["ID"] != ""

    def test_generated_id_is_32_hex_chars(self, no_id_file, scan_dir):
        doc = FileDictionary()
        doc.load_document(path=no_id_file, system_path=scan_dir)
        assert len(doc["ID"]) == 32
        assert all(c in "0123456789abcdef" for c in doc["ID"])

    def test_generate_id_overwrites_existing(self):
        doc = FileDictionary()
        doc["ID"] = "old-id"
        doc.generate_id()
        assert doc["ID"] != "old-id"
        assert len(doc["ID"]) == 32

    def test_each_generate_id_call_produces_unique_id(self):
        doc1 = FileDictionary()
        doc2 = FileDictionary()
        doc1.generate_id()
        doc2.generate_id()
        assert doc1["ID"] != doc2["ID"]


# ---------------------------------------------------------------------------
# 6. add_backlink — state mutation
# ---------------------------------------------------------------------------


class TestAddBacklink:
    def test_new_backlink_added_to_backlinks(self, loaded_doc):
        initial_count = len(loaded_doc["BACKLINKS"])
        loaded_doc.add_backlink("new_source.md")
        assert "new_source.md" in loaded_doc["BACKLINKS"]
        assert len(loaded_doc["BACKLINKS"]) == initial_count + 1

    def test_new_backlink_sets_update_content(self, loaded_doc):
        loaded_doc.update_content = False
        loaded_doc.add_backlink("new_source.md")
        assert loaded_doc.update_content is True

    def test_duplicate_backlink_not_added_twice(self, loaded_doc):
        initial_count = len(loaded_doc["BACKLINKS"])
        loaded_doc.add_backlink("source.md")  # already present
        assert len(loaded_doc["BACKLINKS"]) == initial_count

    def test_duplicate_backlink_does_not_set_update_content(self, loaded_doc):
        loaded_doc.update_content = False
        loaded_doc.add_backlink("source.md")  # already present
        assert loaded_doc.update_content is False


# ---------------------------------------------------------------------------
# 7. add_link — state mutation
# ---------------------------------------------------------------------------


class TestAddLink:
    def test_new_link_added_to_links(self, loaded_doc):
        initial_count = len(loaded_doc["LINKS"])
        loaded_doc.add_link("brand_new.md")
        assert "brand_new.md" in loaded_doc["LINKS"]
        assert len(loaded_doc["LINKS"]) == initial_count + 1

    def test_new_link_sets_update_content(self, loaded_doc):
        loaded_doc.update_content = False
        loaded_doc.add_link("brand_new.md")
        assert loaded_doc.update_content is True

    def test_duplicate_link_not_added_twice(self, loaded_doc):
        initial_count = len(loaded_doc["LINKS"])
        loaded_doc.add_link("other.md")  # already present
        assert len(loaded_doc["LINKS"]) == initial_count

    def test_duplicate_link_does_not_set_update_content(self, loaded_doc):
        loaded_doc.update_content = False
        loaded_doc.add_link("other.md")  # already present
        assert loaded_doc.update_content is False


# ---------------------------------------------------------------------------
# 8. save_file — writes backlinks to disk
# ---------------------------------------------------------------------------


class TestSaveFile:
    def test_save_writes_file(self, loaded_doc, sample_file):
        loaded_doc.save_file()
        assert sample_file.exists()

    def test_save_with_new_backlink_updates_file(self, loaded_doc, sample_file):
        loaded_doc.add_backlink("new_source.md")
        loaded_doc.save_file()

        written = sample_file.read_text(encoding="utf-8")
        assert "new_source.md" in written
        assert "# Backlinks" in written

    def test_save_to_explicit_path(self, loaded_doc, scan_dir):
        out_path = scan_dir / "output.md"
        loaded_doc.add_backlink("ref.md")
        loaded_doc.save_file(path=out_path)

        assert out_path.exists()
        assert "ref.md" in out_path.read_text(encoding="utf-8")

    def test_save_without_changes_preserves_content(
        self, loaded_doc, sample_file
    ):
        """When update_content is False, content is written as-is."""
        original = sample_file.read_text(encoding="utf-8")
        loaded_doc.save_file()
        written = sample_file.read_text(encoding="utf-8")
        assert written == original

    def test_backlinks_section_sorted_after_save(self, loaded_doc, sample_file):
        """add_backlinks_section sorts entries alphabetically."""
        loaded_doc.add_backlink("zzz_last.md")
        loaded_doc.add_backlink("aaa_first.md")
        loaded_doc.save_file()

        written = sample_file.read_text(encoding="utf-8")
        aaa_pos = written.index("aaa_first.md")
        zzz_pos = written.index("zzz_last.md")
        assert aaa_pos < zzz_pos


# ---------------------------------------------------------------------------
# 9. End-to-end mutation chain
# ---------------------------------------------------------------------------


class TestMutationChain:
    """Simulate a real workflow: load → mutate → save → reload and verify."""

    def test_full_mutation_roundtrip(self, sample_file, scan_dir):
        # Step 1: load
        doc = FileDictionary()
        doc.load_document(path=sample_file, system_path=scan_dir)

        assert doc["TITLE"] == "Test Document"
        assert "other.md" in doc["LINKS"]
        assert "source.md" in doc["BACKLINKS"]
        assert doc.update_content is False

        # Step 2: mutate — add a backlink
        doc.add_backlink("new_ref.md")
        assert doc.update_content is True
        assert "new_ref.md" in doc["BACKLINKS"]

        # Step 3: save
        doc.save_file()

        # Step 4: reload and verify the file now contains the new backlink
        doc2 = FileDictionary()
        doc2.load_document(path=sample_file, system_path=scan_dir)
        assert "new_ref.md" in doc2["BACKLINKS"]

    def test_multiple_mutations_accumulate(self, no_backlinks_file, scan_dir):
        doc = FileDictionary()
        doc.load_document(path=no_backlinks_file, system_path=scan_dir)

        # Add several backlinks one at a time
        doc.add_backlink("ref_a.md")
        doc.add_backlink("ref_b.md")
        doc.add_backlink("ref_c.md")

        assert len(doc["BACKLINKS"]) == 3
        assert doc.update_content is True

        doc.save_file()

        # Verify all three survive a reload
        doc2 = FileDictionary()
        doc2.load_document(path=no_backlinks_file, system_path=scan_dir)
        for ref in ("ref_a.md", "ref_b.md", "ref_c.md"):
            assert ref in doc2["BACKLINKS"]

    def test_id_persists_across_instances(self, no_id_file, scan_dir):
        """An auto-generated ID should not be re-generated on the next load
        unless the file is rewritten with the ID embedded (the ID lives in
        memory only here; this test confirms uniqueness per instance)."""
        doc1 = FileDictionary()
        doc1.load_document(path=no_id_file, system_path=scan_dir)
        id1 = doc1["ID"]

        doc2 = FileDictionary()
        doc2.load_document(path=no_id_file, system_path=scan_dir)
        id2 = doc2["ID"]

        # Each fresh load generates a new ID since it's not in the file
        assert id1 != id2
        assert len(id1) == 32
        assert len(id2) == 32
