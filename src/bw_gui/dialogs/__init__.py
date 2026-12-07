"""Shared dialog services."""

from .form_dialog import FormDialogService, FormField, FormSection
from .service import (
	ChoiceDialogService,
	ChoiceOption,
	FileDialogService,
	MessageDialogService,
	TextPromptDialogService,
)
from .scrollable_popup import ScrollablePopupWindow
from .settings_orchestrator import SettingsDialogOrchestrator
from .settings_dialog import (
	SettingsDialogSpec,
	SettingsFieldSpec,
	SettingsSectionSpec,
	TabbedSettingsDialog,
	coerce_settings_payload,
	open_tabbed_settings_dialog,
)
from .text_font_settings import (
	DEFAULT_TEXT_FONT_FAMILY_LABEL,
	DEFAULT_TEXT_FONT_SIZE_LABEL,
	TEXT_FONT_FAMILY_KEY,
	TEXT_FONT_SIZE_KEY,
	apply_text_font_settings,
	normalize_text_font_settings,
	text_font_settings_fields,
)

__all__ = [
	"ChoiceDialogService",
	"ChoiceOption",
	"FileDialogService",
	"FormDialogService",
	"FormField",
	"FormSection",
	"MessageDialogService",
	"TextPromptDialogService",
	"ScrollablePopupWindow",
	"SettingsDialogOrchestrator",
	"SettingsDialogSpec",
	"SettingsFieldSpec",
	"SettingsSectionSpec",
	"TabbedSettingsDialog",
	"coerce_settings_payload",
	"open_tabbed_settings_dialog",
	"DEFAULT_TEXT_FONT_FAMILY_LABEL",
	"DEFAULT_TEXT_FONT_SIZE_LABEL",
	"TEXT_FONT_FAMILY_KEY",
	"TEXT_FONT_SIZE_KEY",
	"apply_text_font_settings",
	"normalize_text_font_settings",
	"text_font_settings_fields",
]
