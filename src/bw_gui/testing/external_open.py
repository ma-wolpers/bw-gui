"""Test doubles for ``bw_gui.files`` external opening, and the safety net against real windows.

``RecordingOpener`` records what an app would open; pass it as
``configure_app(..., external_opener=RecordingOpener())``.

The safety net is an autouse fixture. Import it in the consumer's ``tests/conftest.py``
(like ``background_windows``)::

    from bw_gui.testing.external_open import block_real_external_open  # noqa: F401

From then on a test that would reach the real system opener (``os.startfile``,
Explorer) fails with ``RuntimeError`` instead of opening a PDF viewer or Explorer on the
developer's screen. Opt-in live tests mark themselves ``@pytest.mark.live_open``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pytest

from bw_gui.files import _external_open

__all__ = ["BlockedOpener", "RecordingOpener", "block_real_external_open"]


@dataclass
class RecordingOpener:
    """``ExternalOpener`` that only records ``(action, path)`` pairs.

    Attributes:
        calls: ``("open_document" | "open_folder" | "reveal", path)`` in call order.
    """

    calls: list[tuple[str, Path]] = field(default_factory=list)

    def open_document(self, path: Path) -> None:
        """Record opening *path* with its default program."""
        self.calls.append(("open_document", Path(path)))

    def open_folder(self, path: Path) -> None:
        """Record showing the folder *path*."""
        self.calls.append(("open_folder", Path(path)))

    def reveal(self, path: Path) -> None:
        """Record showing *path* selected in its folder."""
        self.calls.append(("reveal", Path(path)))


class BlockedOpener:
    """Stands in for the system opener during tests: every action fails loudly."""

    def _refuse(self, path: Path) -> None:
        raise RuntimeError(
            f"test would open {path} in a real program; configure_app(..., external_opener=RecordingOpener())"
        )

    open_document = open_folder = reveal = _refuse


@pytest.fixture(autouse=True)
def block_real_external_open(request, monkeypatch):
    """Replace the system opener by :class:`BlockedOpener` (tests marked ``live_open`` keep it)."""
    if request.node.get_closest_marker("live_open") is None:
        monkeypatch.setattr(_external_open, "_system_opener", BlockedOpener)
    yield
