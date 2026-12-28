"""Section and dialog „Löschfristen“ (``docs/RETENTION_CONTRACT.md``)."""

from __future__ import annotations

from datetime import date

import pytest

from bw_gui.dialogs import (
    RETENTION_KEYS,
    RETENTION_REMAINDER_KEY,
    RETENTION_YEAR_END_KEY,
    RetentionDecision,
    RetentionDialogService,
    RetentionItem,
    retention_settings_section,
)
from bw_gui.dialogs.retention_dialog import _RetentionDialog
from bw_gui.hosting import ModuleHost
from bw_gui.runtime import BwBaseWindow
from bw_gui.testing.tk_root import create_tk_root

DEFAULTS = {
    "retention_year_end": "31.07.", "retention_grace_weeks": 6, "retention_notice_days": 14,
    "retention_remainder": "verwuerfelt",
}
DUE = RetentionItem("mat", "Mat gr6 26-2", "fällig seit 11.09.2027", ("Noten", "Namen"), ("Werte ohne Namen",))
ANNOUNCED = RetentionItem("inf", "Inf gr6 27-1", "fällig ab 11.09.2027", ("Noten",), can_delete=False, suggested_until=date(2027, 12, 1))


def test_section_shows_every_key_with_the_defaults_of_the_program():
    section = retention_settings_section(defaults=DEFAULTS)
    assert {f.key: f.default for f in section.fields} == DEFAULTS
    assert {f.key for f in section.fields} == RETENTION_KEYS


@pytest.mark.parametrize("change", [{RETENTION_REMAINDER_KEY: "etwas"}, {"extra": 1}, None])
def test_section_refuses_defaults_that_do_not_fit(change):
    defaults = {**DEFAULTS, **change} if change else {k: v for k, v in DEFAULTS.items() if k != RETENTION_YEAR_END_KEY}
    with pytest.raises(ValueError):
        retention_settings_section(defaults=defaults)


@pytest.fixture
def dialog(_shared_tk_root, monkeypatch):
    """A real dialog without its modal wait; reasons are required, as a program would."""
    monkeypatch.setattr(_RetentionDialog, "wait_window", lambda self, window=None: None)
    monkeypatch.setattr(_RetentionDialog, "grab_set", lambda self: None)
    checked = []

    def check(key, until, reason):
        checked.append((key, until, reason))
        if not reason:
            raise ValueError("Zum Zurückstellen gehört ein Grund.")

    window = _RetentionDialog("Löschfristen", [DUE, ANNOUNCED], notice="Kopien auf E:", check_deferral=check, parent=_shared_tk_root)
    window.checked = checked
    yield window
    if window.winfo_exists():
        window.destroy()


def _answers(card) -> list[str]:
    return [w.cget("text") for child in card.frame.winfo_children() for w in child.winfo_children() if w.winfo_class() == "TRadiobutton"]


def test_nothing_is_preselected_and_nothing_can_run(dialog):
    assert [card.answer.get() for card in dialog.cards] == ["later", "later"]
    assert dialog.run_button.instate(["disabled"])
    dialog.cancel()
    assert dialog.result is None


def test_announced_items_offer_no_deletion(dialog):
    due, announced = (_answers(card) for card in dialog.cards)
    assert "Jetzt endgültig löschen" in due and "Jetzt endgültig löschen" not in announced


def test_decision_lists_deleted_and_deferred_items(dialog):
    due, announced = dialog.cards
    due.answer.set("delete")
    assert dialog.run_button.cget("text") == "1 endgültig löschen"
    announced.answer.set("defer")
    assert announced.until.get() == "01.12.2027"
    announced.reason.set("Nachprüfung läuft")
    dialog.ok()
    assert dialog.result == RetentionDecision(("mat",), {"inf": (date(2027, 12, 1), "Nachprüfung läuft")})


def test_refused_postponement_keeps_the_dialog_open_and_names_the_reason(dialog):
    due, _announced = dialog.cards
    due.answer.set("defer")
    for until, reason, message in (("bald", "Grund", "Datum"), ("01.12.2027", "", "Grund")):
        due.until.set(until)
        due.reason.set(reason)
        dialog.ok()
        assert dialog.winfo_exists() and dialog.result is None and message in due.error.message
    due.answer.set("later")
    assert due.error.message == ""


def test_service_refuses_items_it_cannot_tell_apart(_shared_tk_root):
    for items in ([], [DUE, DUE]):
        with pytest.raises(ValueError):
            RetentionDialogService().ask("x", items, check_deferral=lambda *_a: None, parent=_shared_tk_root)


class _App(BwBaseWindow):
    def __init__(self) -> None:
        super().__init__(title="Probe", geometry="640x480", start_maximized=False)

    def build_content(self, parent) -> None:
        self.parent = parent


@pytest.mark.parametrize("hub", [None, {"retention_grace_weeks": 2}])
def test_the_hub_decides_only_if_it_offers_the_setting(hub):
    host = create_tk_root(lambda: ModuleHost(start_maximized=False, retention_settings=(lambda: hub) if hub else None))
    try:
        host.add_module("probe", "Probe", _App)
        window = host.show("probe")
        assert window.owns_retention_settings is (hub is None)
        assert window.effective_retention_settings(DEFAULTS) == (hub or DEFAULTS)
    finally:
        host.tk_root.destroy()
