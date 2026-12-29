"""Shared menu components."""

from .context_menu import ContextMenu, show_context_menu
from .custom_menu_bar import CustomMenuBar, MenuDefinition, MenuItem
from .native_toggles import NativeMenuToggle, add_menu_checkbox, add_menu_switch
from .standard_menu import MenuSectionSpec, build_standard_menu_definitions, section_spec

__all__ = [
	"ContextMenu",
	"CustomMenuBar",
	"MenuDefinition",
	"MenuItem",
	"MenuSectionSpec",
	"NativeMenuToggle",
	"add_menu_checkbox",
	"add_menu_switch",
	"build_standard_menu_definitions",
	"section_spec",
	"show_context_menu",
]
