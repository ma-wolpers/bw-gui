"""When the menu's focus watch looks and when it does not (``MenuFocusWatch``, no Tk)."""

from bw_gui.menu._menu_focus import MenuFocusWatch


class _FakeRoot:
    """Stands in for the Tk root: only the calls `suspended`/`_close_if_outside`
    themselves make, no real Tk widgets needed."""

    def __init__(self):
        self.after_idle_calls = 0

    def after_idle(self, _fn):
        self.after_idle_calls += 1
        return f"idle-{self.after_idle_calls}"

    def after_cancel(self, _job_id):
        pass


def _watch(*, is_open: bool = True):
    """A watch on a menu that is open (or not), its fake root and the list of closings."""
    root = _FakeRoot()
    closed: list[bool] = []
    watch = MenuFocusWatch(
        root, is_open=lambda: is_open, contains=lambda _widget: False, close=lambda: closed.append(True)
    )
    return watch, root, closed


def test_the_check_is_a_noop_while_suspended():
    watch, _root, closed = _watch()
    with watch.suspended():
        assert watch._suspend_depth == 1
        watch._close_if_outside()  # would normally close
        assert closed == []


def test_watchdog_rearms_exactly_once_after_the_outermost_suspension_ends():
    watch, root, _closed = _watch()
    with watch.suspended():
        pass
    assert watch._suspend_depth == 0
    assert root.after_idle_calls == 1


def test_nested_suspension_only_rearms_after_the_outermost_exit():
    watch, root, _closed = _watch()
    with watch.suspended():
        with watch.suspended():
            assert watch._suspend_depth == 2
        assert watch._suspend_depth == 1
        assert root.after_idle_calls == 0  # inner exit must not rearm yet
    assert watch._suspend_depth == 0
    assert root.after_idle_calls == 1


def test_no_rearm_scheduled_when_no_popups_are_open():
    watch, root, _closed = _watch(is_open=False)
    with watch.suspended():
        pass
    assert root.after_idle_calls == 0
