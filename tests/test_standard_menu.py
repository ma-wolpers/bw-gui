from bw_gui.menu import MenuItem
from bw_gui.menu.standard_menu import build_standard_menu_definitions, section_spec
import pytest


def _items():
    return (MenuItem(type="command", label="X"),)


def test_standard_menu_preserves_core_order_and_help_last():
    definitions = build_standard_menu_definitions(
        file_section=section_spec("file", _items),
        edit_section=section_spec("edit", _items),
        view_section=section_spec("view", _items),
        extra_sections=(section_spec("debug", _items, label="Debug", alt="d"),),
        help_section=section_spec("help", _items),
    )

    assert [entry.key for entry in definitions] == ["file", "edit", "view", "debug", "help"]
    assert [entry.label for entry in definitions] == ["Datei", "Bearbeiten", "Ansicht", "Debug", "Hilfe"]


def test_standard_menu_uses_fallback_metadata_for_unknown_key():
    definitions = build_standard_menu_definitions(
        extra_sections=(section_spec("runtime", _items),),
    )

    assert len(definitions) == 1
    assert definitions[0].key == "runtime"
    assert definitions[0].label == "Runtime"
    assert definitions[0].alt == "r"


def test_standard_menu_rejects_duplicate_keys():
    with pytest.raises(ValueError, match="Duplicate menu section key"):
        build_standard_menu_definitions(
            file_section=section_spec("file", _items),
            extra_sections=(section_spec("file", _items),),
        )


class _FakeWindow:
    """Nur die zwei Aktionen, die der Datei-Provider von BwBaseWindow anhängt."""

    def open_settings(self):
        pass

    def close(self):
        pass


def test_file_provider_ends_with_settings_then_quit():
    from bw_gui.runtime.base_window import BwBaseWindow

    window = _FakeWindow()
    items = BwBaseWindow._make_file_provider(window, _items)()
    assert [(item.type, item.label) for item in items] == [
        ("command", "X"),
        ("separator", ""),
        ("command", "Einstellungen"),
        ("command", "Beenden"),
    ]
    assert items[-1].command == window.close and items[-2].command == window.open_settings


def test_file_provider_without_program_items_has_no_separator():
    from bw_gui.runtime.base_window import BwBaseWindow

    items = BwBaseWindow._make_file_provider(_FakeWindow(), None)()
    assert [item.label for item in items] == ["Einstellungen", "Beenden"]
