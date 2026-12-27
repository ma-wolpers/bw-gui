# Idle preload contract

`bw_gui.runtime.idle_preload` runs optional warm-up work (a deferred import,
a font registration) when the user has not touched keyboard or mouse for a
few seconds. Programs move expensive imports out of their start path (lazy
import at first use) and hand the same import to the preloader, so it is
usually done before it is needed, without slowing the start.

## API

- `preload_when_idle(widget, key, task)`: queue `task` (no arguments) under
  the name `key` in the queue of `widget`'s Tk interpreter.
- `pending_preloads(widget) -> tuple[str, ...]`: keys still waiting, in run
  order (for tests and diagnostics).
- `IDLE_AFTER_MS` (3000): how long input must have been quiet.

## Invariants

1. **One queue per interpreter.** Every window and every module in a
   `ModuleHost` shares it (`runtime_for(root).part`). A key runs at most once
   per interpreter: queuing a key that is waiting or already ran does nothing.
   This makes double registration (an app alone and as a module, two windows)
   harmless.
2. **Order and pace.** Tasks run in the order they were queued, one per check,
   on the Tk main thread via `after`. Before each task the preloader asks
   `user_idle_ms` again, so user input between two tasks stops the chain until
   the next quiet phase. A task queued by a running task goes to the end.
3. **When is the user idle.** `user_idle_ms(widget) >= IDLE_AFTER_MS`. It is
   system-wide (see `runtime/user_idle.py`): input in another program also
   counts as activity, so nothing preloads while the user types anywhere.
   Where Tk cannot tell (`None`), the queue counts as idle once
   `IDLE_AFTER_MS` have passed since its first task was queued (plain delay).
4. **A timer only while there is work.** With an empty queue no `after` is
   pending; queuing starts checking every `POLL_MS` (500 ms).
5. **Errors stay inside.** An exception of a task is logged
   (`logging.getLogger("bw_gui.runtime.idle_preload")`, with traceback) and the
   task counts as done (no retry). Nothing reaches Tk's
   `report_callback_exception`, the next task still runs.
6. **Lifetime.** Destroying the root cancels the pending check and drops the
   queue (`InterpreterRuntime.on_destroy`). No callback outlives the root.
7. **Tasks are optional and idempotent.** The program must work the same
   without them: a preload only does earlier what the real path does on first
   use (e.g. `importlib.import_module(name)` of a module imported lazily
   there). A task never builds widgets or changes visible state.

## Limitations

- `GRENZE:` A running task blocks the UI for its duration; input arriving
  then is handled right after. Tasks are kept to one step (one import, one
  font registration, roughly < 0.3 s); a longer warm-up is split into several
  keys.
- `GRENZE:` Idle is system-wide: while the user works in another program,
  preloading waits. That is wanted (no stutter while typing anywhere); the
  lazy path covers the rest.
