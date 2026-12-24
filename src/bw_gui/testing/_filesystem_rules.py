"""Rule tables of ``filesystem_guard``: which calls count as which file-system access.

Data only; the matching logic lives in ``filesystem_guard``. Categories
(``FILE_SERVICE_CONTRACT.md``, Prinzip F):

* ``handles`` -- open or read a file directly (``open``, ``Path.read_text``, log files).
* ``mutation`` -- create, write, move, copy or delete (``Path.write_text``, ``os.replace``,
  ``shutil.rmtree``).
* ``process`` -- start programs or hand files to them (``subprocess``, ``os.startfile``).
* ``temp`` -- temporary files and folders (``tempfile``).
* ``read_boundary`` -- third-party readers given a path (Pillow, PyMuPDF, ``zipfile``,
  reportlab fonts, ``PhotoImage(file=...)``).
* ``write_boundary`` -- third-party writers (``.save(``/``.savefig(`` in modules that
  import such a library, reportlab canvases).
* ``query`` -- existence, metadata and listings (``exists``, ``stat``, ``iterdir``,
  ``os.path.*``, ``glob``) -- stage B.
* ``module_file`` -- reading ``__file__`` (allowed only in ``AssetRoot`` and bootstrap).
* ``core_import`` -- a module of the app core imports ``bw_gui``.
* ``expected_errors`` -- a literal ``expected_errors=`` entry the export service rejects
  (same rule as ``check_expected_errors``; see ``_filesystem_error_checks``).
* ``dead_oserror_handler`` -- ``except`` of the ``OSError`` family around a ``try`` body
  that reaches the file system only through ``bw_gui.files`` (can never fire, F7).
* ``oserror_handler`` -- every ``except`` of the ``OSError`` family: the **audit list**
  for step 6 of each app block, never a binding stage (a handler around a third-party
  call may be right).
"""

from __future__ import annotations

STAGE_A = (
    "handles",
    "mutation",
    "process",
    "temp",
    "read_boundary",
    "write_boundary",
    "module_file",
    "core_import",
    "expected_errors",
    "dead_oserror_handler",
)
STAGE_B = ("query",)
AUDIT = ("oserror_handler",)
BINDING = STAGE_A + STAGE_B
CATEGORIES = BINDING + AUDIT

QUALIFIED_CALLS: dict[str, str] = {
    **dict.fromkeys(
        (
            "open", "io.open", "os.open", "os.fdopen", "codecs.open", "gzip.open", "bz2.open", "lzma.open",
            "shelve.open", "sqlite3.connect", "logging.FileHandler", "logging.handlers.RotatingFileHandler",
            "logging.handlers.TimedRotatingFileHandler", "logging.handlers.WatchedFileHandler",
        ),
        "handles",
    ),
    **dict.fromkeys(
        (
            "os.remove", "os.unlink", "os.rename", "os.renames", "os.replace", "os.mkdir", "os.makedirs",
            "os.rmdir", "os.removedirs", "os.chmod", "os.utime", "os.link", "os.symlink", "os.truncate",
            "shutil.copy", "shutil.copy2", "shutil.copyfile", "shutil.copytree", "shutil.move", "shutil.rmtree",
            "shutil.make_archive", "shutil.unpack_archive", "shutil.copymode", "shutil.copystat",
        ),
        "mutation",
    ),
    **dict.fromkeys(
        (
            "subprocess.run", "subprocess.Popen", "subprocess.call", "subprocess.check_call",
            "subprocess.check_output", "subprocess.getoutput", "subprocess.getstatusoutput", "os.system",
            "os.startfile", "os.popen", "os.execv", "os.execl", "os.spawnv", "os.spawnl",
            "webbrowser.open", "webbrowser.open_new", "webbrowser.open_new_tab",
        ),
        "process",
    ),
    **dict.fromkeys(
        (
            "tempfile.mkstemp", "tempfile.mkdtemp", "tempfile.mktemp", "tempfile.NamedTemporaryFile",
            "tempfile.TemporaryDirectory", "tempfile.TemporaryFile", "tempfile.SpooledTemporaryFile",
            "tempfile.gettempdir",
        ),
        "temp",
    ),
    **dict.fromkeys(
        (
            "PIL.Image.open", "fitz.open", "fitz.Document", "pymupdf.open", "pymupdf.Document", "zipfile.ZipFile",
            "tarfile.open", "pptx.Presentation", "openpyxl.load_workbook", "docx.Document",
            "reportlab.pdfbase.ttfonts.TTFont",
        ),
        "read_boundary",
    ),
    **dict.fromkeys(
        (
            "reportlab.pdfgen.canvas.Canvas", "reportlab.platypus.SimpleDocTemplate",
            "reportlab.platypus.BaseDocTemplate", "matplotlib.backends.backend_pdf.PdfPages",
        ),
        "write_boundary",
    ),
    **dict.fromkeys(
        (
            "os.path.exists", "os.path.lexists", "os.path.isfile", "os.path.isdir", "os.path.islink",
            "os.path.ismount", "os.path.getsize", "os.path.getmtime", "os.path.getctime", "os.path.getatime",
            "os.path.realpath", "os.path.samefile", "os.listdir", "os.scandir", "os.walk", "os.stat", "os.lstat",
            "os.access", "glob.glob", "glob.iglob",
        ),
        "query",
    ),
}
"""Fully qualified callables (after resolving the module's imports) and their category."""

PATH_METHODS: dict[str, tuple[str, int, int]] = {
    "open": ("handles", 0, 1),
    "read_text": ("handles", 0, 1),
    "read_bytes": ("handles", 0, 0),
    "write_text": ("mutation", 1, 2),
    "write_bytes": ("mutation", 1, 1),
    "mkdir": ("mutation", 0, 3),
    "unlink": ("mutation", 0, 1),
    "rmdir": ("mutation", 0, 0),
    "rename": ("mutation", 1, 1),
    "replace": ("mutation", 1, 1),
    "touch": ("mutation", 0, 2),
    "chmod": ("mutation", 1, 1),
    "symlink_to": ("mutation", 1, 2),
    "hardlink_to": ("mutation", 1, 1),
    "exists": ("query", 0, 0),
    "is_file": ("query", 0, 0),
    "is_dir": ("query", 0, 0),
    "is_symlink": ("query", 0, 0),
    "is_mount": ("query", 0, 0),
    "stat": ("query", 0, 0),
    "lstat": ("query", 0, 0),
    "iterdir": ("query", 0, 0),
    "glob": ("query", 1, 1),
    "rglob": ("query", 1, 1),
    "resolve": ("query", 0, 1),
    "samefile": ("query", 1, 1),
    "owner": ("query", 0, 0),
    "group": ("query", 0, 0),
}
"""``pathlib.Path`` methods: ``name -> (category, min, max positional arguments)``.

They count only on a receiver that is not ``self``/``cls`` and not an imported module,
and only with a positional argument count the ``pathlib`` signature allows (``str.replace``
needs two, ``Path.replace`` one). ``open`` additionally needs no argument or a string
literal mode.
"""

WRITER_LIBRARIES = frozenset({"PIL", "matplotlib", "fitz", "pymupdf", "pptx", "openpyxl", "docx", "reportlab"})
"""Top-level modules whose import turns ``.save(``/``.savefig(`` into ``write_boundary``."""

WRITER_METHODS = frozenset({"save", "savefig", "ez_save"})

WIN32_FILE_APIS: dict[str, str] = {
    "CreateFileW": "handles",
    "GetFileAttributesW": "query",
    "SetFileAttributesW": "mutation",
    "SetFileTime": "mutation",
    "MoveFileExW": "mutation",
    "DeleteFileW": "mutation",
    "CopyFileW": "mutation",
    "ReplaceFileW": "mutation",
}
"""Win32 file functions called through ``ctypes`` (any receiver, e.g. ``kernel32``)."""

ARCHIVE_OPENERS = frozenset({"zipfile.ZipFile", "tarfile.open"})
"""Readers that become ``write_boundary`` with a literal mode ``w``/``a``/``x``."""

MEMORY_STREAMS = frozenset({"BytesIO", "StringIO"})
"""In-memory streams: a reader/writer given one (or only ``stream=``) touches no file."""

PATH_KEYWORDS = frozenset({"filename", "file", "fp", "path", "filepath"})
"""Keywords through which a third-party reader/writer gets a path without a positional one."""

FILE_ARGUMENT_POSITION = {"reportlab.pdfbase.ttfonts.TTFont": 1}
"""Readers whose file is not the first positional argument (``TTFont(name, file)``); default 0."""

FILE_KEYWORD_CALLS = frozenset({"PhotoImage", "BitmapImage"})
"""Calls that read a file when given ``file=...`` (``read_boundary``)."""

OSERROR_FAMILY = frozenset(
    {
        "OSError", "IOError", "EnvironmentError", "FileNotFoundError", "FileExistsError", "PermissionError",
        "IsADirectoryError", "NotADirectoryError",
    }
)
