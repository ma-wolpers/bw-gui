"""Helpers for rendering consistent shortcut labels and hints."""

from .label_formatter import (
	compose_action_label,
	compose_hover_text,
	compose_hover_text_for_intent,
	compose_menu_label,
	format_shortcut_label,
	humanize_key_group,
	humanize_shortcut,
)
from .overview import OVERVIEW_GROUP_KEY, OverviewEntry, iter_overview_lines, overview_line, registry_overview_entries

__all__ = [
	"OVERVIEW_GROUP_KEY",
	"OverviewEntry",
	"compose_action_label",
	"compose_hover_text",
	"compose_hover_text_for_intent",
	"compose_menu_label",
	"format_shortcut_label",
	"humanize_key_group",
	"humanize_shortcut",
	"iter_overview_lines",
	"overview_line",
	"registry_overview_entries",
]
