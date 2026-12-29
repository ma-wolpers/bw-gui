"""CanvasTextEditor on a real Tk root: text on the page, field in a box, the ways to end it (off-screen window)."""

from __future__ import annotations

from dataclasses import replace
from tkinter import font as tkfont

import pytest

import bw_gui.runtime.screen_placement as sp
from bw_gui.contracts.screen_geometry import MonitorInfo, MonitorSource, Rect
from bw_gui.runtime import topmost_window, ui
from bw_gui.testing.keys import press_key
from bw_gui.widgets import CanvasTextEditor, CanvasTextLook, Suggestion, TextRejection

LOOK = CanvasTextLook("Segoe UI", 20, "#d62828", "#ffffff")
CTRL = 0x4
WORK = Rect(-3000, 0, 0, 1000)


@pytest.fixture
def canvas(_shared_tk_root):
    top = ui.Toplevel(_shared_tk_root)
    top.geometry("500x300-3000+0")
    widget = ui.Canvas(top)
    widget.pack(fill="both", expand=True)
    top.update()
    yield widget
    top.destroy()


@pytest.fixture
def editor(canvas):
    return CanvasTextEditor(canvas)


def _window(canvas):
    windows = [item for item in canvas.find_all() if canvas.type(item) == "window"]
    assert len(windows) == 1
    return windows[0]


def _open_page(editor, text="", *, original=None, done=None, at=(100, 50), **options):
    done = done if done is not None else []
    editor.open("ziel", (*at, *at), text, original=original, on_done=done.append, look=LOOK, **options)
    return done


def test_a_page_text_can_be_bold(canvas, editor):
    for bold, weight in ((False, "normal"), (True, "bold")):
        editor.open("ziel", (100, 50, 100, 50), "Text", original="Text", on_done=print, look=replace(LOOK, bold=bold))
        assert tkfont.Font(root=canvas, font=editor.field.text["font"]).actual("weight") == weight
        editor.cancel()


def test_a_page_text_stands_where_the_drawn_text_will_and_grows(canvas, editor):
    _open_page(editor, "kurz")
    canvas.update()
    window, text = _window(canvas), editor.field.text
    x, y, _width, height = text.bbox("1.0")
    assert (text.winfo_rootx() - canvas.winfo_rootx() + x, text.winfo_rooty() - canvas.winfo_rooty() + y) == (100, 50)

    font = tkfont.Font(root=canvas, family="Segoe UI", size=-20)
    before = canvas.bbox(window)
    text.insert("end", " und viel länger\nzweite Zeile")
    canvas.update()
    after = canvas.bbox(window)
    assert after[:2] == before[:2]
    assert after[2] - before[2] == font.measure("kurz und viel länger") - font.measure("kurz")
    assert after[3] - before[3] == font.metrics("linespace")
    assert text.cget("wrap") == "none" and height > 0


def test_a_message_below_a_page_text_has_room(canvas, editor):
    _open_page(editor, "x", validate=lambda _text: "Das geht hier leider nicht, weil es schon einen gibt")
    window = _window(canvas)
    canvas.update()
    before = canvas.bbox(window)
    editor.commit()
    canvas.update()
    after = canvas.bbox(window)
    assert after[2] - after[0] >= 240 and after[3] > before[3] + 10


def test_a_page_text_keeps_the_colours_of_the_page(editor):
    _open_page(editor, "x")
    text = editor.field.text
    assert (text.cget("foreground"), text.cget("background"), text.cget("insertbackground")) == ("#d62828", "#ffffff", "#d62828")


def test_enter_starts_a_new_line_and_ctrl_enter_commits(editor):
    done = _open_page(editor, "eins")
    assert press_key(editor.field.text, "Return") is False
    assert editor.is_open and done == []
    assert press_key(editor.field.text, "Return", state=CTRL) is True
    assert done == ["eins"] and not editor.is_open


def test_enter_commits_a_single_line(editor):
    done = _open_page(editor, "eins", single_line=True)
    assert press_key(editor.field.text, "Return") is True
    assert done == ["eins"]


def test_only_a_changed_text_is_reported_but_a_new_one_always(editor):
    done = _open_page(editor, "alt", original="alt")
    editor.commit()
    assert done == []
    _open_page(editor, "neu", original="alt", done=done)
    editor.commit()
    _open_page(editor, "", original=None, done=done)
    editor.commit()
    assert done == ["neu", ""]


def test_escape_reports_nothing(editor):
    done = _open_page(editor, "verworfen")
    assert press_key(editor.field.text, "Escape") is True
    assert done == [] and not editor.is_open and editor.target is None


def test_on_done_runs_once_with_a_closed_editor_and_may_open_the_next(canvas, editor):
    seen = []

    def done(text):
        seen.append((text, editor.is_open, [canvas.type(item) for item in canvas.find_all()]))
        if text == "eins":
            editor.open("b", (0, 0, 0, 0), "zwei", original=None, on_done=done, look=LOOK)

    editor.open("a", (0, 0, 0, 0), "eins", original=None, on_done=done, look=LOOK)
    editor.commit()
    assert seen == [("eins", False, [])] and editor.target == "b"
    editor.leave()
    editor.leave()
    assert [entry[0] for entry in seen] == ["eins", "zwei"]


def test_opening_another_editor_leaves_the_first(canvas, editor):
    done = _open_page(editor, "eins")
    _open_page(editor, "zwei", done=done)
    assert done == ["eins"]
    _window(canvas)


def test_a_failing_on_done_leaves_no_editor_behind(canvas, editor):
    def fail(_text):
        raise RuntimeError("boom")

    editor.open("a", (0, 0, 0, 0), "x", original=None, on_done=fail, look=LOOK)
    with pytest.raises(RuntimeError):
        editor.commit()
    assert not editor.is_open and canvas.find_all() == ()


def test_a_rejected_text_stays_open_on_commit_and_goes_on_leave(editor):
    def validate(text):
        return TextRejection("gibt es schon", "eins (Kopie)") if text == "eins" else None

    done = _open_page(editor, "eins", validate=validate)
    editor.commit()
    assert editor.error_message == "gibt es schon" and editor.field.get() == "eins (Kopie)"
    editor.field.set("eins")
    editor.leave()
    assert done == [] and not editor.is_open


def test_after_close_comes_before_the_report(canvas):
    order = []
    editor = CanvasTextEditor(canvas, after_close=lambda target: order.append(("zu", target)))
    editor.open("a", (0, 0, 0, 0), "x", original=None, on_done=lambda text: order.append(("text", text)), look=LOOK)
    editor.commit()
    assert order == [("zu", "a"), ("text", "x")]


def test_a_field_in_a_box_fills_it_and_follows_move(canvas, editor):
    editor.open("a", (10, 20, 210, 120), "x", original="x", on_done=lambda _text: None, min_height=40)
    window = _window(canvas)
    assert canvas.coords(window) == [12.0, 22.0]
    assert (float(canvas.itemcget(window, "width")), float(canvas.itemcget(window, "height"))) == (196.0, 96.0)
    editor.move((30, 20, 130, 40))
    assert canvas.coords(window) == [32.0, 22.0]
    assert (float(canvas.itemcget(window, "width")), float(canvas.itemcget(window, "height"))) == (96.0, 40.0)


# -- suggestions -------------------------------------------------------------------------

TEXTS = ("Einheit fehlt", "Einheit falsch", "Rechenweg fehlt")


def _fitting(typed: str) -> list[Suggestion]:
    return [Suggestion(text, text) for text in TEXTS if text.lower().startswith(typed.lower()) and text != typed]


def _labels(editor) -> list[str]:
    return [item.label for item in editor.suggestions.items]


def _type(canvas, editor, text: str) -> None:
    editor.field.text.insert("insert", text)
    canvas.update()


def test_a_new_text_offers_suggestions_at_once_and_typing_narrows_them(canvas, editor):
    done = _open_page(editor, suggest=_fitting)
    canvas.update()
    assert _labels(editor) == list(TEXTS) and editor.suggestions.selected is None
    _type(canvas, editor, "ein")
    assert _labels(editor) == list(TEXTS[:2])
    _type(canvas, editor, "x")
    assert not editor.suggestions.visible and editor.is_open and done == []


def test_a_stored_text_offers_them_only_after_a_change(canvas, editor):
    _open_page(editor, "Ein", original="Ein", suggest=_fitting)
    canvas.update()
    assert not editor.suggestions.visible
    _type(canvas, editor, "h")
    assert _labels(editor) == list(TEXTS[:2])


def test_enter_takes_only_a_marked_suggestion_and_the_text_can_still_be_changed(canvas, editor):
    done = _open_page(editor, "ein", suggest=_fitting)
    text = editor.field.text
    assert press_key(text, "Return") is False and press_key(text, "Up") is False  # none is marked: both belong to the text
    assert press_key(text, "Down") is True and press_key(text, "Return") is True
    canvas.update()
    assert editor.field.get() == "Einheit fehlt" and not editor.suggestions.visible and done == []
    _type(canvas, editor, "!")
    assert not editor.suggestions.visible
    assert press_key(text, "Return", state=CTRL) is True and done == ["Einheit fehlt!"]


def test_one_click_takes_a_suggestion(canvas, editor):
    done = _open_page(editor, "ein", suggest=_fitting)
    canvas.update()
    listbox = editor.suggestions._list
    x, y, _width, height = listbox.bbox(1)
    listbox.event_generate("<ButtonPress-1>", x=x + 5, y=y + height // 2)
    canvas.update()
    assert editor.field.get() == "Einheit falsch" and editor.is_open and not editor.suggestions.visible and done == []


def test_escape_closes_the_list_first_and_then_the_editor(canvas, editor):
    done = _open_page(editor, "ein", suggest=_fitting)
    assert press_key(editor.field.text, "Escape") is True
    assert editor.is_open and not editor.suggestions.visible
    assert press_key(editor.field.text, "Escape") is True
    assert not editor.is_open and done == []


def test_every_ending_closes_the_list(canvas, editor):
    for end in (editor.commit, editor.leave, editor.cancel):
        _open_page(editor, "ein", suggest=_fitting)
        assert editor.suggestions.visible
        end()
        assert not editor.suggestions.visible
    _open_page(editor, "ein")
    assert not editor.suggestions.visible  # the next text has none


def test_the_list_stands_below_the_field_and_goes_when_the_canvas_scrolls(canvas, editor, monkeypatch):
    monkeypatch.setattr(sp, "get_monitor_info", lambda *_a, **_k: MonitorInfo(WORK, WORK, MonitorSource.WIN32, True))
    canvas.configure(scrollregion=(0, 0, 500, 2000))
    _open_page(editor, "eins\nein", suggest=lambda _typed: [Suggestion("Einheit", "Einheit")])
    canvas.update()
    text, popup = editor.field.text, topmost_window(canvas)
    assert (popup.winfo_rootx(), popup.winfo_rooty()) == (text.winfo_rootx(), text.winfo_rooty() + text.winfo_height() + 2)
    canvas.yview_scroll(1, "units")
    canvas.update()
    assert editor.is_open and not editor.suggestions.visible


def test_a_single_line_takes_a_marked_suggestion_before_it_ends(canvas, editor):
    done = _open_page(editor, "ein", single_line=True, suggest=_fitting)
    text = editor.field.text
    assert press_key(text, "Down") is True and press_key(text, "Return") is True
    assert editor.is_open and done == []
    assert press_key(text, "Return") is True and done == ["Einheit fehlt"]
