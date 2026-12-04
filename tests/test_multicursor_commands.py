"""Befehlstabelle des Multi-Cursor-Textes und ``MultiCursorController.invoke`` (Menü-Weg).

Die nativen Fälle fangen die virtuellen Ereignisse mit einem Instanz-Handler ab, der
``"break"`` liefert: Die Tests berühren nie die echte Zwischenablage.
"""

from __future__ import annotations

import pytest

from bw_gui.contracts.key_spec import KeySpec, overlaps
from bw_gui.contracts.multicursor_commands import MULTICURSOR_COMMANDS, multicursor_command
from bw_gui.testing.keys import press_key
from multicursor_support import (  # noqa: F401  (Fixtures werden über den Namen genutzt)
    CTRL,
    _drag,
    _heads,
    _load,
    _three_lines,
    _type,
    _value,
    clipboard,
    mc,
    text,
)


def _recorder(text, events):
    """Fängt die nativen Zwischenablage-Ereignisse ab und protokolliert sie."""
    seen = []
    for event in events:
        text.bind(event, lambda _e, name=event: (seen.append(name), "break")[1])
    return seen


def test_table_names_and_keys():
    assert [command.name for command in MULTICURSOR_COMMANDS] == ["undo", "redo", "cut", "copy", "paste", "select_all"]
    assert multicursor_command("redo").keys == (KeySpec.parse("Ctrl+Y"), KeySpec.parse("Ctrl+Shift+Z"))
    assert multicursor_command("copy").primary_key == KeySpec.parse("Ctrl+C")
    specs = [spec for command in MULTICURSOR_COMMANDS for spec in command.keys]
    assert not any(overlaps(a, b) for i, a in enumerate(specs) for b in specs[i + 1:])


def test_unknown_name_raises():
    with pytest.raises(ValueError, match="bogus"):
        multicursor_command("bogus")


def test_controller_binds_exactly_the_table(mc):
    bound = {entry[0].binding_id: entry[0].keys for entry in mc._binder._entries}
    assert bound == {f"multicursor.{command.name}": command.keys for command in MULTICURSOR_COMMANDS}


def test_invoke_unknown_name_raises(mc):
    with pytest.raises(ValueError, match="bogus"):
        mc.invoke("bogus")


def test_invoke_copy_cut_paste_while_active_use_the_clipboard(text, mc, clipboard):
    _load(text, "one two\nthree four\n")
    text.tag_add("sel", "1.0", "1.3")
    text.mark_set("insert", "1.3")
    _drag(text, "2.0", "2.5")
    mc.invoke("copy")
    assert clipboard.text == "one\nthree"
    mc.invoke("cut")
    assert _value(text) == " two\n four\n"
    mc.invoke("paste")
    assert _value(text) == "one two\nthree four\n"


def test_invoke_while_inactive_generates_the_native_events(text, mc, clipboard):
    _load(text, "abc")
    seen = _recorder(text, ("<<Copy>>", "<<Cut>>", "<<Paste>>"))
    for name in ("copy", "cut", "paste"):
        mc.invoke(name)
    assert seen == ["<<Copy>>", "<<Cut>>", "<<Paste>>"]
    assert clipboard.text is None and _value(text) == "abc"


def test_invoke_select_all_ends_the_mode_and_selects_everything(text, mc):
    _three_lines(text, mc)
    assert mc.is_active()
    mc.invoke("select_all")
    assert not mc.is_active()
    assert text.index("sel.first") == "1.0" and text.compare("sel.last", ">=", "end-1c")


def test_invoke_undo_with_empty_stack_is_silent(text, mc):
    _load(text, "abc")
    mc.invoke("undo")
    mc.invoke("redo")
    assert _value(text) == "abc"


def test_invoke_undo_restores_cursors_like_the_key(text, mc):
    _three_lines(text, mc)
    before = _heads(mc)
    _type(text, "X")
    mc.invoke("undo")
    assert _value(text) == "aaa\nbbb\nccc\n" and mc.is_active() and _heads(mc) == before
    mc.invoke("redo")
    assert _value(text) == "Xaaa\nXbbb\nXccc\n"
    press_key(text, "z", state=CTRL)
    assert _value(text) == "aaa\nbbb\nccc\n"
