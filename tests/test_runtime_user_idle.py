"""`user_idle_ms`: the user-idle query never raises and reports "unknown" as ``None``."""

from __future__ import annotations

import tkinter as tk
from types import SimpleNamespace

from bw_gui.runtime import user_idle_ms


def _widget_answering(answer):
    def call(*args):
        assert args == ("tk", "inactive")  # never "reset": that would touch the system's screensaver timer
        if isinstance(answer, Exception):
            raise answer
        return answer

    return SimpleNamespace(tk=SimpleNamespace(call=call))


def test_reports_milliseconds_and_none_when_unknown() -> None:
    assert user_idle_ms(_widget_answering(1234)) == 1234
    assert user_idle_ms(_widget_answering("56")) == 56
    assert user_idle_ms(_widget_answering(-1)) is None
    assert user_idle_ms(_widget_answering(tk.TclError("no such command"))) is None
    assert user_idle_ms(_widget_answering("kaputt")) is None


def test_a_real_root_answers_with_a_number_or_none(_shared_tk_root) -> None:
    value = user_idle_ms(_shared_tk_root)
    assert value is None or value >= 0
