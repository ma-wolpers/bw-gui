# Retention contract („Löschfristen“)

Programs that keep personal data of a school year delete it after a period. bw-gui offers
the visible part once for every program: the settings section „Löschfristen“
(`bw_gui.dialogs.retention_settings`) and the dialog that asks before anything is deleted
(`bw_gui.dialogs.retention_dialog`).

bw-gui knows **no rule**. When data is due, what is deleted and what may remain is decided
by the program and the package that owns the rule (in this program family
`stammbuch.retention`); bw-gui does not import it.

## Invariants

1. **Nothing is deleted by bw-gui, and nothing is preselected.** The dialog returns a
   `RetentionDecision`; every item starts at „Später entscheiden“. Closing the window, Escape
   and „Schließen“ return `None` and change nothing.
2. **Announced is not due.** An item with `can_delete=False` can only be put off, never
   deleted from the dialog.
3. **The program checks a postponement.** The dialog reads the date (`TT.MM.JJJJ`) and
   passes date and reason to `check_deferral`; a `ValueError` is shown at that item and
   keeps the dialog open. The dialog has no rule of its own about reasons or latest dates.
4. **The program says what it cannot reach.** `notice` is shown below the list at all times
   (backups, other computers, cloud versions).
5. **Raw values, defaults from outside.** `retention_settings_section(defaults=…)` takes the
   default values from the owner of the rule and raises `ValueError` if a key is missing,
   unknown, or the default remainder is no known choice. So the two packages cannot drift
   apart silently. Programs store the values raw, as for „Darstellung“.
6. **One period per window.** In a `ModuleHost` the hub decides for all modules:
   `ModuleHost(retention_settings=…)` returns its stored values. A module asks
   `BwBaseWindow.effective_retention_settings(own)` and shows the section only if
   `BwBaseWindow.owns_retention_settings` is true. A host without that callable leaves the
   setting to the modules, so nothing disappears before the hub offers it.
   The callable is asked at every use, on the Tk thread; it must not open windows.
7. **Re-entrancy.** The dialog is modal and calls only `check_deferral`, on OK, never while
   it is being built.

## Fields

| Key | Field |
|---|---|
| `retention_year_end` | last day of the school year, `TT.MM.` |
| `retention_grace_weeks` | weeks from there to the due day |
| `retention_notice_days` | days of notice before the due day |
| `retention_remainder` | `verwuerfelt` or `nichts` |
