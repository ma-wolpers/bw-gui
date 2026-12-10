"""``bw_gui.files.context`` and ``export_settings``: app context and the settings snapshot.

Defaults (decisions 44/46): PDFs open after export, a locked target blocks the export.
Unknown or missing raw values give the defaults; the snapshot is swapped as a whole.
"""

from __future__ import annotations

import threading

import pytest

from bw_gui.files import context
from bw_gui.files.export_settings import (
    LOCKED_TARGET_POLICY_KEY,
    OPEN_AFTER_EXPORT_KEY,
    ExportSettings,
    export_settings_from,
    normalize_export_settings,
)


@pytest.fixture(autouse=True)
def _fresh_context():
    context.reset_app_context()
    yield
    context.reset_app_context()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, {OPEN_AFTER_EXPORT_KEY: True, LOCKED_TARGET_POLICY_KEY: "error"}),
        ({}, {OPEN_AFTER_EXPORT_KEY: True, LOCKED_TARGET_POLICY_KEY: "error"}),
        (
            {OPEN_AFTER_EXPORT_KEY: None, LOCKED_TARGET_POLICY_KEY: None},
            {OPEN_AFTER_EXPORT_KEY: True, LOCKED_TARGET_POLICY_KEY: "error"},
        ),
        (
            {OPEN_AFTER_EXPORT_KEY: False, LOCKED_TARGET_POLICY_KEY: "alternate_name"},
            {OPEN_AFTER_EXPORT_KEY: False, LOCKED_TARGET_POLICY_KEY: "alternate_name"},
        ),
        (
            {OPEN_AFTER_EXPORT_KEY: "false", LOCKED_TARGET_POLICY_KEY: "neu"},
            {OPEN_AFTER_EXPORT_KEY: True, LOCKED_TARGET_POLICY_KEY: "error"},
        ),
        ({OPEN_AFTER_EXPORT_KEY: 0, "fremd": 1}, {OPEN_AFTER_EXPORT_KEY: True, LOCKED_TARGET_POLICY_KEY: "error"}),
    ],
)
def test_normalize_gives_defaults_for_missing_and_unknown_values(raw, expected):
    assert normalize_export_settings(raw) == expected


def test_blattwerks_stored_value_stays_valid():
    """Blattwerk's existing key and value need no migration (decision 48)."""
    assert export_settings_from({"export_locked_target_policy": "alternate_name"}).locked_target_policy == (
        "alternate_name"
    )


def test_snapshot_is_immutable_and_validated():
    settings = ExportSettings()
    with pytest.raises(AttributeError):
        settings.open_after_export = False  # type: ignore[misc]
    with pytest.raises(ValueError):
        ExportSettings(locked_target_policy="neu")


def test_defaults_before_apply_and_swap_as_a_whole():
    assert context.current_export_settings() == ExportSettings(True, "error")
    before = context.current_export_settings()
    applied = context.apply_export_settings({OPEN_AFTER_EXPORT_KEY: False, LOCKED_TARGET_POLICY_KEY: "alternate_name"})
    assert context.current_export_settings() is applied
    assert before == ExportSettings(True, "error")  # an export holding the old snapshot sees no change


def test_apply_from_many_threads_always_leaves_a_complete_snapshot():
    variants = [
        {OPEN_AFTER_EXPORT_KEY: False, LOCKED_TARGET_POLICY_KEY: "alternate_name"},
        {OPEN_AFTER_EXPORT_KEY: True, LOCKED_TARGET_POLICY_KEY: "error"},
    ]
    threads = [threading.Thread(target=context.apply_export_settings, args=(variants[i % 2],)) for i in range(40)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert context.current_export_settings() in {export_settings_from(v) for v in variants}


def test_app_context_must_be_configured():
    with pytest.raises(RuntimeError, match="configure_app"):
        context.app_context()


def test_configure_app_validates_and_can_be_replaced():
    first = context.configure_app("Kursplaner", ["pdf", "ics"])
    assert context.app_context() is first
    assert first.export_kinds == frozenset({"pdf", "ics"})
    second = context.configure_app("Kursplaner", ["pdf"])
    assert context.app_context() is second
    with pytest.raises(ValueError):
        context.configure_app(" ", ["pdf"])
    with pytest.raises(ValueError):
        context.configure_app("X", ["PDF"])
    with pytest.raises(ValueError):
        context.configure_app("X", [""])


def test_configure_keeps_the_export_settings():
    context.apply_export_settings({OPEN_AFTER_EXPORT_KEY: False})
    context.configure_app("Korrektor", ["pdf"])
    assert context.current_export_settings().open_after_export is False
