# File Service Contract (`bw_gui.files`)

Status: **skeleton (bw-gui plan, step 4.1a)**. The sections marked *follows* are filled
by the commits 4.1b–4.1h; the invariants below are binding from now on.

## Prinzip F

App code does not touch the file system itself. Opening, reading, writing, moving,
deleting, temp files, external programs, third-party readers and writers, queries and
the app's own location all go through `bw_gui.files`. `bw_gui.testing.filesystem_guard`
detects violations (categories and baseline: `FILESYSTEM_INVENTORY.md`).

Role-based exceptions (worded the same in the guard):

1. `bw_gui/files/` itself.
2. **Pre-bw_gui bootstrap:** entry scripts and `bw_libs/`. Their error logs must work
   when `bw_gui` cannot be imported at all.
3. `tests/`.
4. Bundled assets, read-only, only through `AssetRoot`. `__file__` is allowed only as
   the anchor of `AssetRoot(__file__, ...)` (the guard does not count it there) and in
   the bootstrap.

For bw-gui itself, `bw_gui/testing/` is an exception class too (guards read source
files, `line_limits` runs git). The self-guard `tests/test_filesystem_self_guard.py`
asserts all binding categories over `src/bw_gui` with `exclude_dirs=("files", "testing")`.

**Guard (binding since 4.1h).** Apps switch on stage A (`STAGE_A`) in their 4.2 block and
stage B (`STAGE_B`, `query`) in 4.3 by asserting
`find_offenders(app_root, STAGE_A, core_dirs=(...)) == {}` in
`tests/test_no_raw_file_io.py`. There are no exception lists; a deliberate exception is a
counted opt-out line `# bw-files: <category> <reason>`. Besides the access categories,
stage A holds two error rules:

- `expected_errors`: a literal `expected_errors=(...)` entry that `check_expected_errors`
  rejects. The guard calls that same function for every entry it can resolve without
  importing third-party code (builtins, `bw_gui.*`, `BroadExpectedError(cls, reason="…")`).
- `dead_oserror_handler` (F7): `except` of the `OSError` family around a `try` body that
  reaches the file system only through `bw_gui.files`. It can never fire, because
  `FileServiceError` is no `OSError`; catch `FileServiceError` or a subclass instead.

`oserror_handler` (every `OSError`-family handler) is the audit list (`AUDIT`) for step 6
of each app block and never binding.

## Invariants (binding)

**Tk-free.** No module of `bw_gui.files` imports `tkinter` or a Tk-bound bw-gui package
(`runtime`, `widgets`, `dialogs`, `theming`, `menu`, `shortcuts`). `files` may import the
standard library and `bw_gui.files.*`. Checked statically by
`tests/test_files_tk_free.py`. (Importing the `bw_gui` package itself loads `tkinter`;
"Tk-free" means `files` never *uses* Tk, so it works in worker threads, CLIs and
without a display.)

**Platform isolation.** Win32 calls (`ctypes`, `CreateFileW`, attributes, times) live only
in `files/_platform_ops.py` and `files/_platform_share.py` (reading with delete sharing,
POSIX replace). Every other module calls their functions.

**Readers never block writers; short locks are retried** (spike 2026-12-22, user decision
2026-12-22 "A + C"):

- On Windows every `read_*` and the source of `copy_file` are opened with read, write
  **and delete** sharing. Another handle (in the same app, e.g. a background preload, or
  in another one) may replace, rename or delete the file meanwhile; the reader finishes
  the old content.
- Every replacing publish (`atomic_*`, `copy_file`, `move(REPLACE)`, exports) renames
  with POSIX semantics (`FileRenameInfoEx`), so such a reader does not block it. A file
  system without POSIX rename (FAT/exFAT, some shares) falls back to `os.replace`.
- The lock probe `is_locked` opens with `DELETE` and full sharing: it reports exactly the
  handles that block this replace (share mode R or RW, e.g. a viewer).
- Publishing, `move` and `delete_file` retry a **lock** briefly (`_lock_retry`, 4 × 0.25 s,
  formerly only the export). Missing files, write protection and missing rights fail at
  once; a lasting lock ends in `FileLockedError`.
- **GRENZE:** On a file system without POSIX rename a delete-sharing reader blocks the
  replace again (access denied, not retried).

**Errors.** Everything `files` raises for a file-system problem is a `FileServiceError`:

| Class | Meaning | Typical cause |
|---|---|---|
| `FileMissingError` | the file or folder does not exist | `FileNotFoundError` |
| `FileAlreadyExistsError` | the target exists and the operation must never overwrite (`REFUSE`) | `FileExistsError` |
| `FileAccessError` | access refused | `PermissionError`, other access errors |
| `FileLockedError(FileAccessError)` | open in another program, cannot be replaced right now | WinError 5/32/33 on a writable file |
| `FileReadOnlyError(FileAccessError)` | the file is write-protected | WinError 5 on a read-only file |
| `FileParseError` | read, but the content is not valid (JSON, CSV, ...) | parse errors given in `parse_errors=` |
| `ExportFailedError` | an export could not be published (*follows*, 4.1f) | |
| `ExternalOpenError` | opening a file or folder in another program failed (*follows*, 4.1e) | |

- `FileServiceError` does **not** inherit from `OSError`, so an `except OSError` cannot
  swallow it by accident. The original `OSError` is kept as `__cause__`.
- Each error carries `path` (the file concerned) and a German message for the user that
  names the file.
- `to_file_service_error(error, path)` is the one translation from `OSError` to these
  classes. A read-only target is told apart from a locked one by its attribute, not by
  the error code (both give WinError 5, see spike).
- Programming errors (`TypeError`, `ValueError`, ...) are never translated; they
  propagate unchanged.

**Threads.** All functions of `files` except the app context are stateless and safe to
call from any thread. The app context (*follows*, 4.1d) is configured once in the
composition root before any worker starts; `ExportSettings` is an immutable snapshot
swapped as a whole.

**Cleanup.** After **success**, a failing cleanup (temp file, temp folder) never fails the
operation; it is logged. After a **failure**, the original exception stays primary and
the cleanup error is attached with `add_note`.

**GRENZE:** Atomic replace is guaranteed only on the same local file system. Network
and cloud folders may show intermediate states.

## Reading (`files.read`)

- `read_bytes`, `read_text` (universal newlines, like `Path.read_text`), `read_json`,
  `read_parsed(path, parse, parse_errors=...)`.
- Undecodable text is a `FileParseError`. In `read_parsed`, only the exceptions listed in
  `parse_errors` become `FileParseError`; every other exception of `parse` propagates.
- `read_or_default(path, default, *, tolerate, parse=None, parse_errors=())` and the
  `read_text_or_default`/`read_json_or_default` shortcuts return the default **only** for
  the categories named in `tolerate`, which has no default value:
  - `"missing"`: `FileMissingError`;
  - `"unreadable"`: any other `FileServiceError` except a parse error (access, lock, I/O);
  - `"invalid"`: `FileParseError`.

  Programming errors are never tolerated. This replaces Kursplaner's
  `bw_libs/safe_read.py`, which swallowed every exception.

## Atomic writing (`files.write`)

- `atomic_output_path(target, *, on_existing=REPLACE)` yields a temp path; writers that
  want a path (`save`, `savefig`, Chrome) write there. When the block ends without an
  exception, the temp is published.
- The temp is `.{stem}.{token}.tmp{suffix}` in the target folder. The suffix stays last
  so format-by-extension writers keep working. The parent folder is created if missing.
- Publishing: `fsync` the temp (always), then `REPLACE` replaces atomically (POSIX
  rename on Windows, see "Readers never block writers"), and `REFUSE` uses the
  no-replace rename, raising `FileAlreadyExistsError` if the target exists. The rename
  itself is the check, so there is no race. A short lock is retried.
- If the block raises or publishing fails, the target is unchanged and the temp is
  removed (cleanup rule). A block that wrote nothing raises `RuntimeError`.
- The target never inherits mode bits from the temp. A write-protected target raises
  `FileReadOnlyError` and stays protected.
- `atomic_write_bytes`, `atomic_write_text` and `atomic_write_json` are built on it.
  The golden bytes are the same as before: UTF-8 without BOM, line endings as given,
  JSON with `indent=2`, `ensure_ascii=False` and no final newline. A non-`str` text
  raises `TypeError`.
- `bytes_writer(data)` is the export writer for content already complete in memory (a
  ZIP built in `io.BytesIO`, a PNG, an encoded CSV): it creates the temp it is given
  exclusively and writes the captured bytes. The app renders without touching the
  file system; an `OSError` is left to the export service (category `io`).
- `open_append_stream(target)` is for log-like files. It creates the folder and the
  file, writes line endings as given, and is not atomic.

## Temp files (`files.temp`)

- `scratch_dir(prefix)` yields a fresh folder and removes it with its content.
- `scratch_file(name, suffix=...)` yields a not-yet-existing path in its own scratch
  folder, without an open handle, so external programs can write it on Windows.
- Both follow the cleanup rule.

## App data folder (`files.paths`)

`AppPaths.discover(app_name, portable_markers=(".portable",), start_dir=None, *, ensure=True)`
behaves as `bw_libs/app_paths.py` did:

- a portable marker in the start folder or a parent selects `<root>/.appdata/<name>`;
- otherwise `%APPDATA%/<name>` is used, falling back to `~/.<name lower>`;
- by default the folder is created. `ensure=False` only resolves the folder, for the
  Blattwerk config migration and the aiza loader.

## Queries (`files.query`)

- `exists`, `is_file`, `is_dir`; `file_entry(path)` returns an `Entry` or `None`.
- `list_entries(folder, include_hidden=True)` returns `Entry` objects (path, `is_dir`,
  size, `mtime_ns`, hidden, `ctime_ns` as an extra change signal for caches only), sorted by name, without following links. It uses
  `os.scandir`: on Windows the listing already carries size, time and attributes, so
  there is no extra `stat` per file (speed check S3).
- `find_files(folder, pattern, recursive=False)` returns sorted files. A missing folder
  gives an empty list.
- Prefer "read or default" to "exists, then read": the file can vanish in between.
- Pure path arithmetic (`/`, `with_suffix`, `absolute`, `home`) is not file-system
  access.
- `real_path(path)` is `Path.resolve()` (not strict) behind the file layer: absolute,
  links followed, the real spelling of existing parts, missing parts kept. For "two
  spellings, one file" (duplicate checks, "inside that folder?"); `OSError` becomes a
  `FileServiceError`.
- `same_file(first, second)` is `os.path.samefile`: the objects, not the spellings (case,
  mapped drives, links). `False` if either is missing or `""`; other `OSError` becomes a
  `FileServiceError`, so "unknown" stays the caller's decision.
- **An empty string is no path** (4.3, 2026-12-25): `os.path.exists("")` is `False`, but
  `Path("")` is the current folder. `exists`/`is_file`/`is_dir("")` are `False`,
  `file_entry("")` is `None`, `find_files("")` is `[]`, `list_entries("")` raises
  `FileMissingError`, `real_path("")` raises `ValueError` (a programming error: the answer
  would be a guess). A `Path` object cannot be checked (`Path("") == Path(".")`), so apps
  pass strings from settings and dialogs on unchanged.

## Operations (`files.ops`)

- `ensure_dir`, `delete_file(missing_ok=False)`, `delete_tree(missing_ok=False)`.
- `delete_empty_dir(path, missing_ok=False)` removes a folder only if it is empty and
  returns `False` when content is left (an expected outcome, no error); it never
  deletes content. For cleaning up folders an app created itself.
- `move(src, dst, on_existing=REFUSE)` never overwrites by default
  (`FileAlreadyExistsError`); `REPLACE` must be asked for.
- `copy_file(src, dst, *, on_existing, preserve_metadata=True)`: `on_existing` is
  required (no default). Order: content into the hidden temp next to `dst` → `fsync` →
  metadata on the **temp** → publish; nothing touches `dst` afterwards, so the new file
  never shows an intermediate state.
  - `preserve_metadata=True` takes exactly the mode bits (Windows: write protection)
    and `atime`/`mtime` in ns from the source, explicitly via `os.utime`/`os.chmod`. When
    replacing, the source's metadata wins, not the old target's.
  - `preserve_metadata=False`: content only, default rights, time = now.
  - Never copied: ACLs, owner/group, creation time, extended attributes, alternate data
    streams, file flags.
  - A write-protected temp is published normally. If publishing fails, the cleanup
    lifts the protection of **this temp only** before deleting it; a user's file is
    never unprotected.
- `set_hidden(path, hidden=True) -> bool` sets or clears the Windows HIDDEN attribute
  and keeps all others (POSIX: no-op, `True`). An atomic replace makes the new file
  visible, so an app with a hidden file sets the attribute again after each save.
  `False` means Windows refused; a missing file is `FileMissingError`.
- `set_readonly(path, readonly)` sets or lifts write protection. `files` never lifts
  it by itself; an app calls this only as an explicit decision for a file it owns
  (Namenfit: its hidden progress log, user decision 2026-12-14).
- **GRENZE:** `move` renames, so both paths must be on the same drive. On POSIX,
  moving a folder with `REFUSE` checks the target first; the gap is not closed there.
- Domain transactions (Korrektor `pdf_replacement`) stay in the apps and use these
  operations; `files` has no transaction abstraction.

## Identity and metadata (`files.metadata`)

For apps that must recognise a file again or reproduce it exactly (Blattwerk's
file-type migration); everyday code does not need it.

- `file_status(path, *, follow_links=True) -> FileStatus`: one `stat` as frozen data
  (size, `mtime_ns`, `atime_ns`, `birthtime_ns` or `None`, `dev`/`ino`, Windows
  `attributes`, `readonly`, `is_dir`, `is_link_or_reparse`; properties `hidden`,
  `is_cloud_placeholder`, `same_file_as(other)` only with a known file ID).
  `follow_links=False` describes a link itself.
- `create_new_file(path, data) -> FileStatus`: exclusive create, `fsync`, no temp file;
  an existing file is `FileAlreadyExistsError` and stays unchanged. A crash can leave a
  shorter file, which callers tell apart by comparing content.
- `flush_file(path)`, `set_times(path, *, atime_ns, mtime_ns)`.
- `set_creation_time(path, ns) -> bool` and `transfer_attributes(path, attributes) -> bool`
  (HIDDEN/SYSTEM/ARCHIVE; READONLY only via `set_readonly`): `False` when Windows
  refused; a creation time never fails an operation.
- Never-overwrite renaming is `move` with `REFUSE`.
- **GRENZE:** creation time and attributes exist on Windows only (POSIX: `False`, no-op, `0`).

## Process locks (`files.locks`)

- `try_acquire(path)` returns a `ProcessLock`, or `None` if another process holds it.
  `release()` is idempotent. `held_elsewhere(path)` checks without keeping the lock;
  `remove_stale(path)` deletes a lock file nobody holds.
- The lock is an OS byte lock (`msvcrt.locking`/`fcntl.flock`). The system frees it when
  the process ends, so a crash never leaves a held lock.
- The protocol on top (Blattwerk: app instance vs. migration) stays in the app.

## Bundled assets (`files.assets`)

- `AssetRoot(__file__, "icons")` is the only allowed use of `__file__` outside the
  bootstrap.
- `read_bytes`/`read_text` keep a process-wide byte cache (S6). `path_for_library(name)`
  is for libraries that need a path (Tk `PhotoImage(file=)`, `registerFont`, Chrome);
  the file must exist.
- A name that leaves the root (`..`, absolute) raises `ValueError`. Nothing writes.

## Log files (`files.logs`)

`rotating_handler(path, max_bytes=1_500_000, backup_count=5)` creates the folder.
Bootstrap error logs in entry scripts and `bw_libs` stay outside (exception class 2).

## App context and export settings (`files.context`, `files.export_settings`)

- `configure_app(app_id, export_kinds, *, external_opener=None)` is called once in the
  composition root, before workers start. A second call replaces the context and
  leaves the settings alone. `app_context()` raises `RuntimeError` without it (a wiring
  error). Reading and writing need no context; only exports and their follow-up
  actions do.
- `export_kinds` are lower-case content kinds (`"pdf"`, `"csv"`, `"png"` ...). An app with
  `"pdf"` must offer the export settings fields. That one rule is
  `files.export_settings.export_settings_required(export_kinds)`; the offered-check,
  the post-action (only a PDF is opened) and `export_error_text` all use it. An app
  without PDF export keeps the defaults, so a locked target always blocks there.
  `bw_gui.testing.export_settings_check.check_export_settings_offered(spec, export_kinds)`
  returns the missing keys (`[]` = fine).
- **Settings fields** (`bw_gui.dialogs.export_settings`, same pattern as the text field
  font): `export_settings_fields(*, open_label=…, lock_label=…)` returns the switch
  „PDFs nach dem Export automatisch öffnen“ and the choice „Gesperrte Zieldatei“ with the
  options „Fehler melden“ / „Als ‚Name (neu)‘ speichern“; below the choice only the
  explanation of the chosen option is shown. Neither field is `live_apply` (an export
  reads the snapshot at its start, so applying on commit is enough). Apps may rename
  the two labels only; keys, values and defaults come from `files/export_settings.py`.
- Keys, values and defaults live only in `files/export_settings.py` (decision 48):

  | Key | Values | Default |
  |---|---|---|
  | `export_open_after` | `True`/`False` | `True` |
  | `export_locked_target_policy` | `"error"` (block with a warning) / `"alternate_name"` | `"error"` (decisions 44/46) |

  The key and values are Blattwerk's, so a stored choice stays valid. Writing
  "Name (neu)" instead of the requested file only happens after the user explicitly
  chose it.
- `normalize_export_settings(raw)` returns both keys with valid values. A missing key,
  `None`, a non-`bool` "open" value or an unknown policy gives the default; this is the
  dict for the dialog's `initial_values`.
- The app's own store is the only source of the raw values; bw-gui stores nothing.
  `apply_export_settings(raw)` normalizes and swaps the frozen `ExportSettings`
  snapshot as a whole. The app calls it at start and after every settings commit.
  `current_export_settings()` returns the snapshot. An export reads it once at its
  start, so a change during an export never takes half effect.
- **GRENZE:** one context per process (single-process assumption).
  `reset_app_context()` exists for test isolation only. Several apps in one process
  (`bw_gui.hosting.ModuleHost`) share it by turns: `context_state()` saves context and
  settings as one `ContextState`, `restore_context_state(state)` makes it current again
  in one step; the host calls them on every module switch (`MODULE_HOST_CONTRACT.md`,
  invariant 4).

## Child processes (`files.process`)

- `run_program(args, *, timeout, cwd=None, env=None)` runs a program (no shell), waits
  at most `timeout` seconds (required) and returns `ProgramResult(returncode, stdout,
  stderr)` with raw bytes; the caller decodes and judges the exit code (non-zero is
  returned, not raised).
- `env` is the program's complete environment (`None` = inherit); to add a variable
  pass `{**os.environ, "NAME": "value"}`.
- Windows: never a console window (`CREATE_NO_WINDOW`); stdin is closed.
- Errors: `ProgramTimeoutError` (stopped after `timeout`), `ExternalProgramError`
  (could not start); both are `FileServiceError`s.
- The guard's `process` category points here. Not covered: long-running programs with
  their own pipes (Blattwerk's Chrome DevTools pipe stays a documented per-line
  exception) and "open with the default app" (`files._external_open`).

## External opening (`files._external_open`)

- `open_with_default_app(path)`, `open_folder(path)` and `reveal_in_file_manager(path)`
  first check that the target exists (`FileMissingError`, nothing opens). They return
  at once and never wait for the program. A system failure becomes
  `ExternalOpenError` (cause kept).
- They go through the app's `ExternalOpener` (`configure_app(..., external_opener=...)`);
  without one, `SystemOpener` is used. Windows: `os.startfile`; reveal is exactly the
  command line `explorer /select,"<path>"`, its exit code (1 even on success) is never
  read. macOS `open`/`open -R`; other systems `xdg-open` (reveal opens the folder).
- **Tests never open real windows.** `bw_gui.testing.external_open.RecordingOpener`
  records `(action, path)`. The autouse fixture `block_real_external_open`, imported in
  `tests/conftest.py`, replaces the system opener with one that raises `RuntimeError`.
  Opt-in live tests mark themselves `live_open`
  (`BW_GUI_LIVE_OPEN=1 pytest -m live_open tests/live/test_live_open.py`, confirmed
  2026-12-10: the PDF opened, Explorer selected a file whose path has spaces, brackets
  and an umlaut).

## Exports (`files.export`, binding from Rev. 7 + F13)

```text
ExportService(app=None, *, is_locked=None)        # app: configure_app's context
  .prepare_target(target) -> Path                  # before rendering
  .export_file(kind, target, writer, *, on_existing, container=FILE, post_action=True, expected_errors=())
  .post_action_for(artifact) -> PostExportOutcome  # later post action for post_action=False
  .export_batch(kind, target_dir, items, *, on_existing, on_item_failure, preflight=False,
                post_action=True, expected_errors=())
ExportArtifact(path, kind, container: FILE | ZIP)  # path = where it was PUBLISHED
ExportFailure(target, stage: preflight | write | commit, category: file_service | io | declared_format, error)
ExportSkipped(target, reason: exists_refused | preflight_conflict | preflight_failed
                              | duplicate_name | batch_rejected | stopped_after_failure)
PostExportOutcome(action, target, skipped_reason, error)
ExportResult(artifacts, failures, skipped, post_export).status / .raise_on_failure()
```

- **`kind`** is the content (`"pdf"`, `"csv"` ...) and must be declared in `configure_app`
  (otherwise `ValueError`). The **container** is separate: `FILE` or `ZIP` (a ZIP of
  PDFs is `kind="pdf", container=ZIP`). A batch writes `FILE` artifacts into one folder.
- `writer(path)` writes the complete file to the hidden temp next to the target.
  `on_existing` is required.
- **Locked target** (decisions 44/46, from Blattwerk `export_staging`):
  - before rendering, `prepare_target` checks with the lock probe. Under `"error"`
    (default) this gives `ExportFailure(stage="preflight", FileLockedError)` and the
    writer never runs. Under `"alternate_name"` the export goes to "Name (neu).pdf",
    "Name (neu 2).pdf" … (an existing mark is stripped first);
  - a lock that appears during the build is retried at publish (4 × 0.25 s, the common
    `_lock_retry` of every write); only under `"alternate_name"` the alternate names
    follow;
  - a write-protected target is `FileReadOnlyError` (category `file_service`), never a
    lock, and never unprotected.
- **`status`, binding truth table** (`a` artifacts, `f` failures, `s` skipped):

  | a | f | s | status |
  |---:|---:|---:|---|
  | 0 | 0 | 0 | `nothing_written` |
  | 0 | 0 | >0 | `nothing_written` (only skipped, no error) |
  | 0 | >0 | 0 | `failed` |
  | 0 | >0 | >0 | `failed` |
  | >0 | 0 | 0 | `success` |
  | >0 | 0 | >0 | `partial` |
  | >0 | >0 | 0 | `partial` |
  | >0 | >0 | >0 | `partial` |

- **Batch names** are a file name or **one subfolder plus file name** (`Anna/Anna.pdf`,
  `/` or `\` as separator; one folder per person). Not absolute, no drive, at most one
  subfolder; each part not empty, not `.`/`..`, no NUL; on Windows also no device name
  (`CON`, `COM1` … with any suffix), none of `<>:"|?*` and no trailing dot or space. A
  violation is a `ValueError` before anything is written (cleaning data-driven names is
  the consumer's job). The service creates the subfolders; those it created itself are
  removed again if they stay empty (failed or skipped items). The post action opens the
  batch folder, not a subfolder.
- **Duplicates** are always checked first, by the whole path below the batch folder
  (`10a/Anna.pdf` ≠ `10b/Anna.pdf`; Windows: case-insensitive). If there are
  any, nothing is written: the colliding items get `duplicate_name`, all others
  `batch_rejected`.
- **`preflight=True`** checks existence and access per target through `files.query`,
  without writing:
  - with `REFUSE`, an existing target means nothing is written (`exists_refused` for
    it, `preflight_conflict` for the rest);
  - an access error, or a locked target under `"error"`, gives
    `ExportFailure(stage="preflight")` and all items `preflight_failed`.
- **`REFUSE` at commit** without preflight is `ExportSkipped("exists_refused")`, not a
  failure, and does not stop a `STOP` batch.
- **Batch strategy:** each item is atomic; `CONTINUE` goes on; `STOP` skips the rest
  (`stopped_after_failure`). There is no batch rollback.
- **Classification:** `file_service` > `io` > `declared_format`. `expected_errors` may
  not contain `Exception`/`BaseException`, builtins (unless
  `BroadExpectedError(cls, reason)` with a reason, which is logged when used) or
  `OSError`/`FileServiceError` subclasses (`ValueError` at the call).
- **Programming errors:** the item is rolled back (temp removed) and the original
  propagates without a result; in a batch it carries a note naming the item.
- **Post-export action** runs only if the setting is on **and** `kind == "pdf"` **and** at
  least one artifact was committed in this export (an existing target is not enough):
  `FILE` → open the document, `ZIP` → reveal it, batch → open the folder. Otherwise
  `skipped_reason` is `disabled`, `no_artifact`, `not_pdf` or `setting_off`. A failure of
  the action is `PostExportOutcome.error`, never an export failure. An app that
  publishes with `post_action=False` and decides afterwards (Blattwerk: only the GUI's
  single export opens, not a multi-export into a temp folder) calls
  `post_action_for(artifact)`; same rules, settings read at that moment.
- `files` holds no UI texts for export feedback; those live in `dialogs.export_feedback`
  (pure functions, no Tk):
  - `export_error_text(error, *, lock_label=…, policy=None, setting_offered=None)`: the
    service's own message; a locked target under „Fehler melden“ also names the way
    out (close the file, or choose „Als ‚Name (neu)‘ speichern“ in the settings, under
    the app's `lock_label`). The settings part appears only if the app offers the
    field (`setting_offered=None` derives it from the configured export kinds), so an
    app without PDF export never points to a setting that is not there. The cause of
    `raise_on_failure` is recognised.
  - `published_elsewhere_text(requested, published)`: the notice that the file went to
    „Name (neu)“; apps show it whenever `ExportArtifact.path` differs from the requested
    target, so another file than asked for is never written silently.
  - `post_export_error_text(outcome)`: saved, but opening failed.
- **Context (Rev. 8.3, decision 48):** the app context and the settings snapshot are
  process-wide (`configure_app`, `apply_export_settings(raw)` without a context
  argument), unlike Rev. 7's context factory. `ExportService(app=...)` accepts an
  explicit context; tests reset with `reset_app_context()`.

## Spike results (2026-12-10, Windows 11, NTFS, local SSD)

| Case | Result | Consequence |
|---|---|---|
| `os.replace` onto a read-only target | WinError 5, like a file open elsewhere | `FileReadOnlyError` vs. `FileLockedError` by attribute; the write protection is never lifted silently |
| `os.replace` with a read-only temp file | works, target is read-only afterwards | atomic writes do not carry the temp's mode bits; only `copy_file` copies them on purpose |
| `os.rename` onto an existing file | `FileExistsError` (183), both unchanged | basis of "never overwrite" (`REFUSE`, `rename_no_replace`) |
| `os.replace` onto a file open for reading | WinError 5 | matched the exclusive-open lock probe (until 2026-12-22) |
| times set in `ns` | stored in 100-ns ticks, the rest is cut off | tests compare in whole ticks |
| `fsync` in an atomic write (4 KiB) | 1.2 → 2.1 ms per file | always `fsync`, no switch |
| `os.startfile` on a PDF | returns after ~350 ms without waiting for the viewer | the opener does not block |
| `explorer` with `["/select,<path>"]` as a list | opens "Documents" **without** selection (path with spaces/brackets) | never as a list |
| command line `explorer /select,"<path>"` | file selected, exit code still 1 | `reveal_in_file_manager` builds exactly this line; exit code 1 is no error |

### Spike 2026-12-22: reading and replacing at the same time (Windows 11, NTFS)

| Case | Result | Consequence |
|---|---|---|
| Python `open()` reader + `os.replace`/`os.rename`/`os.remove` | WinError 5 / 32 / 32 | Python shares no delete access: every reader blocked every writer |
| reader with delete sharing + `os.rename`/`os.remove` | works; the reader finishes the old content | `read_*` open with delete sharing |
| reader with delete sharing + `os.replace` | still WinError 5 (`MoveFileEx`) | replace via POSIX rename |
| reader with delete sharing + POSIX rename (`FileRenameInfoEx`) | works, target new at once, no leftovers | `_platform_share.replace_file` |
| reader with share R or RW + POSIX rename | WinError 32, target unchanged | a viewer still blocks: lock, retried, then `FileLockedError` |
| write-protected target + POSIX rename | WinError 5 | still `FileReadOnlyError`, never unprotected |
| lock probe "DELETE + full sharing" vs. readers R / RW / RWD / none | locked / locked / free / free | exactly the cases POSIX rename fails: probe now with full sharing |
| cost | 200 replaces: 1.2 → 1.8 ms each | negligible |

## Modules

| Module | Content | Commit |
|---|---|---|
| `files/errors.py` | error classes, `to_file_service_error` | 4.1a |
| `files/_platform_ops.py` | Win32/POSIX primitives: no-replace rename, exclusive create, times, attributes, write protection, lock probe | 4.1a |
| `files/_platform_share.py`, `_lock_retry.py` | reading with delete sharing, POSIX replace; short retry while locked | 4.2 (Korrektor S2b) |
| `files/_cleanup.py` | the one cleanup rule (`run_cleanup`, `remove_file`, `remove_tree`) | 4.1b |
| `files/paths.py`, `read.py`, `write.py`, `temp.py` | `AppPaths`, reading, atomic writing, temp files | 4.1b |
| `files/query.py`, `ops.py`, `locks.py`, `assets.py`, `logs.py` | queries, file operations, process locks, `AssetRoot`, log handlers | 4.1c |
| `files/context.py`, `export_settings.py` | app context, export settings snapshot | 4.1d |
| `files/metadata.py` | `FileStatus`, exclusive create, times, creation time, attributes (public face of the migration primitives) | 4.2 (Blattwerk B3) |
| `files/_external_open.py` | open document, open folder, reveal; `SystemOpener` | 4.1e |
| `files/process.py` | `run_program`: run a tool, wait, raw output, no console window | 4.2 (Korrektor) |
| `files/export.py`, `_export_model.py` | `ExportService` (lock policy, probe, retry, published path, batch, post-action); result model, status table, input checks | 4.1f |
| `dialogs/export_settings.py`, `export_feedback.py`, `testing/export_settings_check.py` | settings fields with option labels/hints, UI texts around an export, the offered-check | 4.1g |
