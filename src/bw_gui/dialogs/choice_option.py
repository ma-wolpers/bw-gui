"""One answer of a choice: the shared value type of the choice dialog and of choice fields in forms.

Lives in its own module because both `service` (``ChoiceDialogService.askchoice``)
and `form_dialog` (``FormField.choices``) use it and `service` imports `form_dialog`;
the name stays importable from ``bw_gui.dialogs`` and ``bw_gui.dialogs.service``.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ChoiceOption:
    """One answer offered by ``ChoiceDialogService.askchoice`` or by a choice field of a form.

    Attributes:
        key: Stable, non-empty identifier returned when this option is chosen.
            Unique within one ``askchoice`` call / one form field.
        label: Text shown to the user (button text, or the entry of a choice field's list).
        description: Optional muted explanation shown directly below the button
            (choice dialog only; a form field shows no descriptions).
        enabled: ``False`` shows the option greyed out and not clickable; its
            description stays visible (use it for the reason). Choice dialog only.
        emphasized: Shows the option as the recommended one (primary button
            style) and gives it the initial focus. At most one per call. Choice dialog only.
    """

    key: str
    label: str
    description: str = ""
    enabled: bool = True
    emphasized: bool = False
