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
]
