"""Run another program and wait for it: the one place apps start child processes.

For tools an app calls and whose result it reads (Korrektor runs Blattwerk's manifest
CLI, Blattwerk prints once through Chrome). ``run_program`` waits for the end,
captures stdout and stderr as bytes (the caller decodes), never opens a console window
on Windows and turns "could not start" and "took too long" into
:class:`ExternalProgramError` / :class:`ProgramTimeoutError`. A non-zero exit code is
**no** error here: the caller decides what the program's answer means.

Not covered: long-running programs with their own pipes (Blattwerk's Chrome DevTools
pipe) and "open with the default app" (``files._external_open``).
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from .errors import ExternalProgramError, ProgramTimeoutError

__all__ = ["ProgramResult", "run_program"]


@dataclass(frozen=True)
class ProgramResult:
    """What a finished program returned: exit code and its raw output."""

    returncode: int
    stdout: bytes
    stderr: bytes


def run_program(
    args: Sequence[str | Path],
    *,
    timeout: float,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> ProgramResult:
    """Run *args* (program first), wait at most *timeout* seconds and return its output.

    Args:
        args: Program and arguments; no shell is involved.
        timeout: Seconds until the program is stopped (required: a hanging tool must
            never freeze the app).
        cwd: Working folder of the program (``None`` = the app's).
        env: The program's **complete** environment (``None`` = inherit the app's).
            Callers that only add a variable pass ``{**os.environ, "NAME": "value"}``.

    Returns:
        Exit code, stdout and stderr; a non-zero exit code is returned, not raised.

    Raises:
        ProgramTimeoutError: The program did not finish within *timeout* (it is stopped).
        ExternalProgramError: The program could not be started (missing, no permission ...).

    Example:
        >>> run_program([sys.executable, "-c", "print(1)"], timeout=10).stdout.strip()
        b'1'
    """
    command = [str(part) for part in args]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            env=dict(env) if env is not None else None,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            creationflags=flags,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise ProgramTimeoutError(
            f"„{Path(command[0]).name}“ hat nach {timeout:g} s nicht geantwortet.", path=Path(command[0])
        ) from error
    except OSError as error:
        raise ExternalProgramError(
            f"„{Path(command[0]).name}“ konnte nicht gestartet werden: {error.strerror or error}", path=Path(command[0])
        ) from error
    return ProgramResult(completed.returncode, completed.stdout or b"", completed.stderr or b"")
