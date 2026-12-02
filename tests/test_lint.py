"""Tests for indxr.lint structural and tag-quality checks."""

from pathlib import Path

from indxr.lint import IndexLinter


def _lint_file(path: Path) -> IndexLinter:
    linter = IndexLinter()
    linter.ingest_file(str(path))
    linter.check_all()
    return linter


def test_clean_index_has_no_errors_or_warnings(tmp_path: Path):
    book_dir = tmp_path / "Book 2"
    book_dir.mkdir()
    idx = book_dir / "Index.md"
    idx.write_text(
        '# Book 2 Notes\n\n'
        'Book 2, Page 1, Slide: "Intro" #tcp #wireshark\n'
        'Book 2, Page 2, Slide: "Filters" #bpf #tcpdump\n',
        encoding="utf-8",
    )

    linter = _lint_file(idx)
    assert [i for i in linter.issues if i.level in ("error", "warning")] == []


def test_book_number_mismatch_from_parent_dir(tmp_path: Path):
    book_dir = tmp_path / "Book 2"
    book_dir.mkdir()
    idx = book_dir / "Index.md"
    idx.write_text(
        'Book 1, Page 1, Slide: "Wrong Book" #wireshark\n'
        'Book 1, Page 2, Slide: "Still Wrong" #bpf\n'
        'Book 2, Page 3, Slide: "Right Book" #tcp\n',
        encoding="utf-8",
    )

    linter = _lint_file(idx)
    book_errors = [i for i in linter.issues if i.level == "error" and i.category == "book"]
    assert len(book_errors) == 1
    assert "2 entries" in book_errors[0].message
    assert "Book 1" in book_errors[0].message
    assert "Book 2" in book_errors[0].message


def test_book_number_mismatch_from_filename(tmp_path: Path):
    idx = tmp_path / "Book 3 Index.md"
    idx.write_text(
        'Book 2, Page 10, Slide: "Wrong Book" #snort\n'
        'Book 3, Page 11, Slide: "Right Book" #suricata\n',
        encoding="utf-8",
    )

    linter = _lint_file(idx)
    book_errors = [i for i in linter.issues if i.level == "error" and i.category == "book"]
    assert len(book_errors) == 1
    assert "1 entry" in book_errors[0].message


def test_mixed_books_in_generic_filename(tmp_path: Path):
    idx = tmp_path / "notes.md"
    idx.write_text(
        'Book 1, Page 1, Slide: "One" #tcp\n'
        'Book 1, Page 2, Slide: "Two" #udp\n'
        'Book 2, Page 3, Slide: "Three" #icmp\n',
        encoding="utf-8",
    )

    linter = _lint_file(idx)
    book_errors = [i for i in linter.issues if i.level == "error" and i.category == "book"]
    assert len(book_errors) == 1
    assert "mixes Book 1" in book_errors[0].message


def test_orphan_tag_line_is_error_but_markdown_heading_is_allowed(tmp_path: Path):
    idx = tmp_path / "Book 1 Index.md"
    idx.write_text(
        '# Book 1 Heading\n'
        'Book 1, Page 46, Slide: "Divide by 16" #base-16\n'
        '#tcp-flags #bit-mask #bpf\n',
        encoding="utf-8",
    )

    linter = _lint_file(idx)
    orphan_errors = [i for i in linter.issues if i.level == "error" and i.tag == "(orphan-tags)"]
    assert len(orphan_errors) == 1
    assert "Line 3" in orphan_errors[0].message


def test_duplicate_page_and_bare_hash_are_warnings(tmp_path: Path):
    idx = tmp_path / "Book 1 Index.md"
    idx.write_text(
        'Book 1, Page 115, Slide: "Fragments" #fragment-offset #\n'
        'Book 1, Page 143, Slide: "Cut (1)" #bash\n'
        'Book 1, Page 143, Slide: "Cut (2)" #tcpdump\n',
        encoding="utf-8",
    )

    linter = _lint_file(idx)
    page_warns = [i for i in linter.issues if i.level == "warning" and i.category == "page"]
    bare_hash_warns = [i for i in linter.issues if i.level == "warning" and i.tag == "#"]
    assert len(page_warns) == 1
    assert "B1:P143" in page_warns[0].message
    assert len(bare_hash_warns) == 1


def test_known_sec503_typos_flagged_as_errors(tmp_path: Path):
    idx = tmp_path / "Book 1 Index.md"
    idx.write_text(
        'Book 1, Page 32, Slide: "Hex" #hexademical #psuedocode #authoritive-zone #secuirtyonion\n',
        encoding="utf-8",
    )

    linter = _lint_file(idx)
    flagged = {i.tag for i in linter.issues if i.level == "error" and i.category == "spelling"}
    assert {"hexademical", "psuedocode", "authoritive", "secuirtyonion"} <= flagged
