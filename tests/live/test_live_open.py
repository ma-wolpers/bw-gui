"""Opt-in live test: the real system opener (FILE_SERVICE_CONTRACT, "External opening").

Run with ``BW_GUI_LIVE_OPEN=1 pytest -m live_open tests/live/test_live_open.py``. It opens
a one-page test PDF from ``tmp_path`` in the default PDF viewer and then shows it
selected in Explorer -- two visible windows; close them afterwards. Whether the file is
really selected can only be confirmed by looking (spike 2026-12-10: the list form opened
"Documents" without a selection, the string form selected the file).
"""

from __future__ import annotations

import os
import sys
import time

import pytest

from bw_gui.files import context, open_with_default_app, reveal_in_file_manager

pytestmark = [
    pytest.mark.live_open,
    pytest.mark.skipif(sys.platform != "win32", reason="win32 only"),
    pytest.mark.skipif(os.environ.get("BW_GUI_LIVE_OPEN") != "1", reason="set BW_GUI_LIVE_OPEN=1"),
]

_MINIMAL_PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 100]>>endobj\n"
    b"trailer<</Root 1 0 R>>\n%%EOF\n"
)


def test_real_open_returns_at_once_and_reveal_selects(tmp_path):
    context.reset_app_context()
    folder = tmp_path / "Ordner mit Leerzeichen (live)"
    folder.mkdir()
    pdf = folder / "bw-gui Öffner-Test [1].pdf"
    pdf.write_bytes(_MINIMAL_PDF)

    started = time.perf_counter()
    open_with_default_app(pdf)
    assert time.perf_counter() - started < 5, "the opener must not wait for the viewer"

    reveal_in_file_manager(pdf)
    time.sleep(2)  # give Explorer time to come up before tmp_path may be cleaned
