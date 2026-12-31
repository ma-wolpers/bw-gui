"""Public theming API for all Blattwerk-family consumer programs.

Import from here, never from the internal submodules directly::

    from bw_gui.theming import (
        configure_ttk_theme,
        configure_tinted_button_style,
        set_theme_intensity,
        theme_canvas,
        theme_text,
        tinted_color,
        tinted_foreground,
        icon_button,
        recolor_photo,
        canvas_fill,
        canvas_tinted_fill,
        canvas_text_fill,
        canvas_outline_color,
        THEME_ORDER,
        DEFAULT_THEME,
    )

Canvas drawing primitives apply theme colors to individual canvas *items*
without returning hex values to the consumer.  Pass a contract token name or
tint seed; bw_gui resolves the actual color internally::

    rect_id = canvas.create_rectangle(x1, y1, x2, y2)
    canvas_fill(canvas, rect_id, token="bg_panel")
    canvas_tinted_fill(canvas, rect_id, color_tint=SEED, degree=0.38,
                       base_token="panel_strong")

Internal bw_gui modules (within this package) must import directly from
``._theme_manager`` or ``._widget_utils`` — never from this ``__init__``.
Consumer programs (kursplaner, kartograph, …) must not import from the
private submodules at all; only the deliberate theming-configuration layer
(``ui_theme.configure_ttk_theme``) may import ``get_theme`` via the private
path ``from bw_gui.theming._theme_manager import get_theme``.
"""

from ._theme_manager import (
    DEFAULT_THEME,
    DEFAULT_THEME_INTENSITY,
    THEME_INTENSITY_LEVELS,
    THEME_ORDER,
    apply_window_theme,
    configure_tinted_button_style,
    configure_ttk_theme,
    get_theme_intensity,
    normalize_theme_key,
    register_theme,
    set_theme_intensity,
    theme_contract_keys,
    tinted_color,
    tinted_foreground,
)
from ._icons import ICON_NAMES, button_icon, refresh_button_icon, set_button_icon
from ._theme_listeners import ThemeChange, register_theme_listener
from ._motion import reduce_motion, set_reduce_motion
from ._text_font import (
    DEFAULT_TEXT_FONT_FAMILY,
    DEFAULT_TEXT_FONT_SIZE,
    MAX_TEXT_FONT_SIZE,
    MIN_TEXT_FONT_SIZE,
    TEXT_FONT_CHOICES,
    TEXT_FONT_ITALIC_NAME,
    TEXT_FONT_NAME,
    normalize_text_font_choice,
    set_text_font,
    text_font_char_width,
)
from ._tree_tags import theme_tree_tags
from ._widget_utils import (
    canvas_domain_fill,
    canvas_domain_outline,
    canvas_fill,
    canvas_outline_color,
    canvas_text_fill,
    canvas_tinted_fill,
    icon_button,
    recolor_photo,
    recolor_photo_domain,
    recolor_photo_token,
    retain_icon_override,
    theme_canvas,
    theme_label_tinted,
    theme_label_token,
    theme_listbox,
    theme_text,
    theme_text_tinted,
    theme_widget_border,
)

__all__ = [
    "ThemeChange",
    "register_theme_listener",
    # Theme configuration
    "configure_ttk_theme",
    "configure_tinted_button_style",
    "apply_window_theme",
    "register_theme",
    "normalize_theme_key",
    "set_theme_intensity",
    "get_theme_intensity",
    "reduce_motion",
    "set_reduce_motion",
    "theme_contract_keys",
    # Color intent utilities (for theming-configuration code only)
    "tinted_color",
    "tinted_foreground",
    # Raw tk widget theming
    "theme_canvas",
    "theme_text",
    "theme_text_tinted",
    "theme_label_token",
    "theme_label_tinted",
    "theme_widget_border",
    "theme_listbox",
    "theme_tree_tags",
    # Shared font of classic Text widgets (settings choice + live switch)
    "set_text_font",
    "normalize_text_font_choice",
    "text_font_char_width",
    "TEXT_FONT_NAME",
    "TEXT_FONT_ITALIC_NAME",
    "TEXT_FONT_CHOICES",
    "DEFAULT_TEXT_FONT_FAMILY",
    "DEFAULT_TEXT_FONT_SIZE",
    "MIN_TEXT_FONT_SIZE",
    "MAX_TEXT_FONT_SIZE",
    # Canvas item drawing primitives
    "canvas_fill",
    "canvas_tinted_fill",
    "canvas_text_fill",
    "canvas_outline_color",
    "canvas_domain_fill",
    "canvas_domain_outline",
    # Composite widgets
    "icon_button",
    # Drawn icons on ttk buttons (docs/ICON_CONTRACT.md)
    "ICON_NAMES",
    "set_button_icon",
    "refresh_button_icon",
    "button_icon",
    "recolor_photo",
    "recolor_photo_domain",
    "recolor_photo_token",
    "retain_icon_override",
    # Constants
    "DEFAULT_THEME",
    "DEFAULT_THEME_INTENSITY",
    "THEME_INTENSITY_LEVELS",
    "THEME_ORDER",
]
