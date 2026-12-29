"""The state of a tool bar (pure)."""

from __future__ import annotations

import pytest

from bw_gui.contracts.tool_bar import ToolBarMemory, ToolBarModel, ToolItem, ToolKind, ToolSlot

RIGHT, WRONG = ToolItem("right", "Richtig", shortcut="r"), ToolItem("wrong", "Falsch", shortcut="f")
STRAIGHT, CURVED = ToolItem("straight", "Pfeil"), ToolItem("curved", "Gebogener Pfeil")
RED, BLUE = ToolItem("red", "Rot", choice="colour"), ToolItem("blue", "Blau", choice="colour")
UNDO = ToolItem("undo", "Rückgängig", ToolKind.COMMAND)
SYNC = ToolItem("sync", "Durchdrücken", ToolKind.TICK)
SLOTS = (
    ToolSlot.single(RIGHT),
    ToolSlot.single(WRONG),
    ToolSlot("arrows", "Pfeile", (STRAIGHT, CURVED), starts_group=True),
    ToolSlot("colour", "Farbe", (RED, BLUE)),
    ToolSlot("undo", "Rückgängig", (UNDO,), own_content=True),
    ToolSlot("sync", "Durchdrücken", (SYNC,)),
    ToolSlot("font", "Schrift", own_content=True),
)


@pytest.fixture
def model() -> ToolBarModel:
    return ToolBarModel(SLOTS)


def test_a_drawer_exists_only_if_there_is_more_than_the_face(model):
    assert [slot.key for slot in model.slots if slot.has_drawer] == ["arrows", "colour", "undo", "font"]


def test_a_slot_shows_its_first_item_until_another_was_used(model):
    assert model.face("arrows") is STRAIGHT and model.face("font") is None
    model.select("curved")
    assert model.face("arrows") is CURVED and model.selected() == "curved"
    model.select("right")
    assert model.face("arrows") is CURVED and not model.is_marked("curved") and model.is_marked("right")


def test_a_slot_that_only_opens_has_no_face_of_its_items_but_they_can_be_chosen(model):
    colours = ToolSlot("colour", "Farbe", (RED, BLUE), opens_only=True)
    model.set_slots([ToolSlot("one", "Eins", (UNDO,), opens_only=True), colours])
    assert [slot.key for slot in model.slots if slot.has_drawer] == ["one", "colour"]
    model.select("blue")
    assert model.face("colour") is None and model.selected("colour") == "blue" and model.is_marked("blue")


def test_two_selections_do_not_disturb_each_other(model):
    model.select("wrong")
    model.select("blue")
    assert (model.selected(), model.selected("colour")) == ("wrong", "blue")
    model.deselect("colour")
    assert model.selected("colour") is None and model.selected() == "wrong" and model.face("colour") is BLUE


def test_only_the_fitting_kind_can_be_chosen_or_ticked(model):
    with pytest.raises(ValueError, match="command"):
        model.select("undo")
    with pytest.raises(ValueError, match="no tick"):
        model.set_ticked("right", True)
    with pytest.raises(KeyError):
        model.select("gone")
    model.set_ticked("sync", True)
    assert model.is_marked("sync")
    model.set_ticked("sync", False)
    assert not model.is_marked("sync")


def test_enabled_is_a_state_of_its_own(model):
    model.select("wrong")
    model.set_enabled("wrong", False)
    assert not model.is_enabled("wrong") and model.is_marked("wrong")
    model.set_enabled("wrong", True)
    assert model.is_enabled("wrong")


def test_only_a_drawer_can_be_pinned_and_it_survives_hiding(model):
    with pytest.raises(ValueError, match="no drawer"):
        model.pin("right")
    model.pin("arrows")
    model.set_hidden(["arrows"])
    assert model.pinned is None and model.memory.pinned == "arrows"
    assert "arrows" not in [slot.key for slot in model.slots]
    model.set_hidden([])
    assert model.pinned == "arrows"
    model.pin(None)
    assert model.pinned is None


def test_the_memory_comes_back_and_ignores_what_is_gone():
    first = ToolBarModel(SLOTS)
    first.select("curved")
    first.pin("colour")
    again = ToolBarModel(SLOTS, first.memory)
    assert again.face("arrows") is CURVED and again.pinned == "colour" and again.selected() is None

    old = ToolBarMemory({"arrows": "removed", "nowhere": "right", "colour": "blue"}, pinned="nowhere")
    other = ToolBarModel(SLOTS, old)
    assert other.face("arrows") is STRAIGHT and other.face("colour") is BLUE and other.pinned is None


def test_other_slots_keep_what_still_exists(model):
    model.select("curved")
    model.select("blue")
    model.pin("arrows")
    model.set_slots(SLOTS[:3])
    assert model.selected() == "curved" and model.selected("colour") is None and model.pinned == "arrows"


def test_equal_keys_are_refused_and_change_nothing(model):
    with pytest.raises(ValueError, match="item keys must be unique: right"):
        model.set_slots([ToolSlot.single(RIGHT), ToolSlot("more", "Mehr", (RIGHT, WRONG))])
    with pytest.raises(ValueError, match="slot keys must be unique: x"):
        model.set_slots([ToolSlot("x", "A"), ToolSlot("x", "B")])
    assert model.slots == SLOTS
