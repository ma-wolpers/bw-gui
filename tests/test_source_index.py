"""Shared walker/read rule/parse cache of the AST guards (``bw_gui.testing._source_index``)."""

from __future__ import annotations

from bw_gui.testing import _source_index as index


def test_walker_is_sorted_and_skips_pycache(tmp_path):
    app = tmp_path / "app"
    (app / "sub").mkdir(parents=True)
    (app / "__pycache__").mkdir()
    for name in ("sub/b.py", "a.py", "__pycache__/c.py", "notes.txt"):
        (app / name).write_text("x = 1\n", encoding="utf-8")

    assert [index.report_key(p, app).replace("\\", "/") for p in index.python_files(app)] == ["app/a.py", "app/sub/b.py"]


def test_read_rule_strips_a_bom(tmp_path):
    path = tmp_path / "bom.py"
    path.write_bytes(b"\xef\xbb\xbfx = 1\n")

    source, tree = index.parse_source(path)

    assert source == "x = 1\n"
    assert tree.body


def test_identical_sources_share_one_parsed_tree(tmp_path):
    first, second = tmp_path / "one.py", tmp_path / "two.py"
    for path in (first, second):
        path.write_text("y = 2\n", encoding="utf-8")

    assert index.parse_source(first)[1] is index.parse_source(first)[1]
    assert index.parse_text("y = 2\n") is index.parse_text("y = 2\n")


def test_rewritten_file_of_equal_size_is_parsed_again(tmp_path):
    """Content keys stay correct when a rewrite falls into the same mtime tick."""
    path = tmp_path / "mod.py"
    path.write_text("a = 1\n", encoding="utf-8")
    before = index.parse_source(path)[1]
    path.write_text("b = 2\n", encoding="utf-8")

    after = index.parse_source(path)[1]

    assert after is not before
    assert after.body[0].targets[0].id == "b"
