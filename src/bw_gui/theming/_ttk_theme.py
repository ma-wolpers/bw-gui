"""ttk style registration for all bw-gui themes (private).

Split out of ``_theme_manager`` (file-size rule): ``configure_ttk_theme`` is the style
catalog of every themed ttk widget; the buttons live in ``_button_styles``.
``_theme_manager`` re-exports the public functions, so existing imports keep working.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ._button_styles import configure_button_styles
from ._classic_widgets import apply_classic_widget_theme
from ._color_math import _mix
from ._theme_manager import _set_current_theme, get_theme
from ._surfaces import configure_surfaces, refresh_derived, strip_colour
from ._ttk_baseline import configure_baseline


# ── TTK baseline (GRENZE(dateigroesse): long by necessity) ───────────────────

def configure_ttk_theme(root: tk.Misc, theme_key: str | None = None) -> None:
    """Configure the shared ttk style baseline for all Blattwerk-family programs.

    Call this **once per theme switch** from inside your ``apply_theme()``
    implementation (or from the constructor if you are not using ``BwBaseWindow``).
    It is idempotent: repeated calls simply overwrite the previous style configuration.

    Requires ``style.theme_use("clam")`` — the function sets this automatically;
    if the clam theme is unavailable (unusual), the call is silently skipped and
    styles are applied on top of whatever theme is active.

    Styles registered:

    *Frames*
        ``TFrame`` (bg_main), ``Surface.TFrame`` (bg_surface), ``Panel.TFrame``
        (panel_strong), ``Toolbar.TFrame`` (panel_strong), ``Settings.Panel.TFrame``
        (bg_surface), ``Settings.Sidebar.TFrame`` (panel_strong).

    *Control strip*
        ``ControlStrip.TFrame`` — accent-tinted toolbar strip.
        ``ControlStripLabel.TLabel`` — Segoe UI Semibold 9 on the strip background.
        ``ControlStrip.TSeparator`` — accent-tinted divider.

    *Segmented toggle buttons*
        ``Segmented.TButton`` — inactive toggle (accent-soft tint).
        ``SegmentedActive.TButton`` — active toggle (full accent bg, bold font).

    *Control strip notebook*
        ``ControlStrip.TNotebook`` / ``ControlStrip.TNotebook.Tab`` — accent-tinted
        tabs; selected tab uses a stronger accent mix.

    *Labels*
        ``TLabel`` (fg_primary), ``Muted.TLabel`` (fg_muted), ``Error.TLabel``
        (danger; validation hints in forms), ``SectionTitle.TLabel``, ``SettingsHint.TLabel``,
        ``Title.TLabel`` (18pt bold), ``Status.TLabel`` (10pt bold).

    *Buttons*
        One family (``_button_styles``): ``TButton`` (compact, neutral),
        ``Action.Tinted.TButton`` (opt-in tint for buttons that open something),
        ``Action.Primary/Warn/Danger/Success.TButton``, the dialog size step
        ``Dialog.TButton``/``Dialog.Action.<Intent>.TButton`` and
        ``SelectedTile.TButton``; old names until every program has moved
        (BAUSTELLE(knopf-familie)).

    *Baseline* (``_ttk_baseline``, applied first)
        Root style ``.`` with every colour option, clam's state maps replaced, and
        the base class styles: ``TEntry``, ``TCombobox``, scrollbars, ``Treeview``
        (+ ``.Heading``), ``TLabelframe``, ``TPanedwindow``/``Sash``,
        ``TCheckbutton``/``TRadiobutton``, ``TNotebook``, ``TScale``, ``TProgressbar``,
        ``TSpinbox``, ``TMenubutton`` … (``docs/THEME_CONTRACT.md``, "ttk baseline").

    *Toggles*
        ``Checkbox.TCheckbutton`` / ``Switch.TCheckbutton`` — image indicators for
        ``bw_gui.widgets.Checkbox`` / ``Switch`` (see ``_toggle_styles`` and
        ``docs/TOGGLE_CONTRACT.md``).

    *Classic Tk widgets*
        ``apply_classic_widget_theme`` (``_classic_widgets``) — every classic Tk
        widget (``Frame``, ``PanedWindow``, ``Canvas``, ``Menu`` …) gets theme colours:
        new ones through the option database, existing ones by a tree walk that
        replaces only system defaults and previous-theme defaults.

    After the styles, theme listeners run exactly once (``register_theme_listener``,
    ``docs/THEME_CONTRACT.md``): native scrollbars, icon buttons and every consumer
    listener follow the switch. A call made while listeners run is deferred and applied
    once afterwards (last request wins; cycles are detected and reported).

    Args:
        root:      Any Tk widget (used to create the ttk.Style instance and to
                   call ``option_add``).
        theme_key: Active theme key.  Falls back to ``DEFAULT_THEME`` if None or
                   unknown.
    """
    from ._theme_listeners import defer_theme_request, notify_theme_changed  # late: avoids a cycle

    if defer_theme_request(root, theme_key):
        return
    _configure_styles(root, theme_key)
    notify_theme_changed(root, theme_key, apply=_configure_styles)


def _configure_styles(root: tk.Misc, theme_key: str | None) -> None:
    """Apply the ttk style baseline of *theme_key* (the style part of ``configure_ttk_theme``)."""
    _set_current_theme(theme_key)
    theme = get_theme(theme_key)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    border = theme["border"]

    apply_classic_widget_theme(root, theme_key)
    configure_baseline(style, theme)

    configure_surfaces(style, theme)

    strip_bg = strip_colour(theme)
    strip_border = _mix(border, theme["accent"], 0.18)
    style.configure(
        "ControlStripLabel.TLabel",
        background=strip_bg,
        foreground=theme["fg_primary"],
        font=("Segoe UI Semibold", 9),
    )
    style.configure("ControlStrip.TSeparator", background=strip_border)

    segmented_bg = _mix(theme["bg_surface"], theme["accent_soft"], 0.35)
    style.configure(
        "Segmented.TButton",
        background=segmented_bg,
        foreground=theme["fg_primary"],
        bordercolor=strip_border,
        lightcolor=strip_border,
        darkcolor=strip_border,
        padding=(12, 5),
        relief="flat",
        font=("Segoe UI", 9),
    )
    style.map(
        "Segmented.TButton",
        background=[("active", _mix(theme["accent_soft"], theme["bg_surface"], 0.30)),
                    ("pressed", _mix(theme["accent_soft"], theme["bg_surface"], 0.30))],
        foreground=[("active", theme["fg_primary"]), ("pressed", theme["fg_primary"])],
    )
    style.configure(
        "SegmentedActive.TButton",
        background=theme["accent"],
        foreground=theme["fg_on_accent"],
        bordercolor=theme["accent"],
        lightcolor=theme["accent"],
        darkcolor=theme["accent"],
        padding=(12, 5),
        relief="flat",
        font=("Segoe UI Semibold", 9),
    )
    style.map(
        "SegmentedActive.TButton",
        background=[("active", theme["accent_hover"]), ("pressed", theme["accent_hover"])],
        foreground=[("active", theme["fg_on_accent"]), ("pressed", theme["fg_on_accent"])],
    )

    tab_bg = _mix(theme["bg_surface"], theme["accent_soft"], 0.15)
    tab_selected_bg = _mix(theme["accent"], theme["bg_surface"], 0.12)
    tab_hover_bg = _mix(theme["accent_soft"], theme["bg_surface"], 0.30)
    style.configure(
        "ControlStrip.TNotebook",
        background=strip_bg,
        bordercolor=strip_border,
        lightcolor=strip_border,
        darkcolor=strip_border,
        tabmargins=(0, 0, 0, 0),
    )
    style.configure(
        "ControlStrip.TNotebook.Tab",
        background=tab_bg,
        foreground=theme["fg_muted"],
        bordercolor=strip_border,
        lightcolor=strip_border,
        darkcolor=strip_border,
        padding=(12, 5),
        font=("Segoe UI", 9),
    )
    style.map(
        "ControlStrip.TNotebook.Tab",
        background=[("selected", tab_selected_bg), ("active", tab_hover_bg)],
        foreground=[("selected", theme["fg_primary"]), ("active", theme["fg_primary"])],
    )

    style.configure("TLabel", background=theme["bg_main"], foreground=theme["fg_primary"])
    style.configure("Muted.TLabel", background=theme["bg_main"], foreground=theme["fg_muted"])
    style.configure("Error.TLabel", background=theme["bg_main"], foreground=theme["danger"])
    style.configure("SectionTitle.TLabel", background=theme["bg_main"], foreground=theme["fg_primary"])
    style.configure("SettingsHint.TLabel", background=theme["bg_main"], foreground=theme["fg_muted"])
    style.configure(
        "Title.TLabel",
        background=theme["bg_main"],
        foreground=theme["fg_primary"],
        font=("Segoe UI", 18, "bold"),
    )
    style.configure(
        "Status.TLabel",
        background=theme["bg_main"],
        foreground=theme["fg_primary"],
        font=("Segoe UI", 10, "bold"),
    )

    configure_button_styles(style, theme)

    from ._toggle_styles import configure_toggle_styles  # late import avoids circular dependency
    configure_toggle_styles(root, style, theme)
    # Derived surface styles last (they copy the content styles' maps); once more when
    # idle, after a program's own theme hook has set its own frame styles.
    tk_root = root._root()
    refresh_derived(tk_root)
    tk_root.after_idle(refresh_derived, tk_root)

