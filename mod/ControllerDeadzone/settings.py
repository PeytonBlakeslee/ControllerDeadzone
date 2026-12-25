"""The mod's options, and loading them from settings files of any age."""

from __future__ import annotations

import json
import math
import shutil
from typing import TYPE_CHECKING, Any

from mods_base import (
    SETTINGS_DIR,
    BoolOption,
    ButtonOption,
    GroupedOption,
    Mod,
    NestedOption,
    SliderOption,
    SpinnerOption,
    ValueOption,
)
from unrealsdk import logging

from .sticks import Axial, Radial

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence
    from pathlib import Path

    from mods_base import BaseOption

    from .sticks import StickConfig

SETTINGS_FILE = SETTINGS_DIR / "ControllerDeadzone.json"
# Names used by old releases, newest first
LEGACY_SETTINGS_FILES = (
    SETTINGS_DIR / "3ControllerDeadzoneControl.json",
    SETTINGS_DIR / "ControllerDeadzoneControl.json",
)

RADIAL = "Radial"
AXIAL = "Axial"
OFF = "Off"


def _percent(identifier: str, name: str, value: int, description: str) -> SliderOption:
    return SliderOption(identifier, value, 0, 100, display_name=name, description=description)


mode = SpinnerOption(
    "deadzone_mode",
    RADIAL,
    [RADIAL, AXIAL, OFF],
    wrap_enabled=True,
    display_name="Deadzone Type",
    description=(
        "Radial: a circular deadzone, for smooth movement in every direction. Recommended.\n"
        "Axial: separate horizontal and vertical deadzones, like the base game.\n"
        "Off: use the game's own deadzones."
    ),
)

_INNER = "How far to move the stick before it does anything. 100% disables the stick."
_OUTER = (
    "How far to move the stick to reach full speed. Lower this if your stick can't reach its edge."
    " Has no effect if not above the inner deadzone."
)
radial_left_enabled = BoolOption(
    "radial_left_enabled",
    value=True,
    display_name="Enabled",
    description="Apply a radial deadzone to the left stick.",
)
radial_left_inner = _percent("radial_left_inner", "Inner Deadzone (%)", 10, _INNER)
radial_left_outer = _percent("radial_left_outer", "Outer Limit (%)", 100, _OUTER)
radial_right_enabled = BoolOption(
    "radial_right_enabled",
    value=True,
    display_name="Enabled",
    description="Apply a radial deadzone to the right stick.",
)
radial_right_inner = _percent("radial_right_inner", "Inner Deadzone (%)", 10, _INNER)
radial_right_outer = _percent("radial_right_outer", "Outer Limit (%)", 100, _OUTER)

_HORIZONTAL = (
    "How far to move the stick left or right before it does anything. 100% disables the direction."
)
_VERTICAL = (
    "How far to move the stick up or down before it does anything. 100% disables the direction."
)
left_enabled = BoolOption(
    "left_enabled",
    value=True,
    display_name="Enabled",
    description="Apply axial deadzones to the left stick.",
)
left_x = _percent("left_x_deadzone", "Horizontal Deadzone (%)", 10, _HORIZONTAL)
left_y = _percent("left_y_deadzone", "Vertical Deadzone (%)", 10, _VERTICAL)
right_enabled = BoolOption(
    "right_enabled",
    value=True,
    display_name="Enabled",
    description="Apply axial deadzones to the right stick.",
)
right_x = _percent("right_x_deadzone", "Horizontal Deadzone (%)", 10, _HORIZONTAL)
right_y = _percent("right_y_deadzone", "Vertical Deadzone (%)", 10, _VERTICAL)

protect_kbm = BoolOption(
    "protect_kbm",
    value=True,
    display_name="Keyboard & Mouse Priority",
    description=(
        "While using the keyboard and mouse, only switch back to the controller once a stick is"
        " moved past the Controller Wake distance."
    ),
)
controller_wake = SliderOption(
    "controller_wake",
    15,
    1,
    25,
    display_name="Controller Wake (%)",
    description=(
        "How far to move a stick to switch from the keyboard and mouse back to the controller. Has"
        " no effect if below the inner deadzone."
    ),
)

ALL_OPTIONS: tuple[ValueOption[Any], ...] = (
    mode,
    radial_left_enabled,
    radial_left_inner,
    radial_left_outer,
    radial_right_enabled,
    radial_right_inner,
    radial_right_outer,
    left_enabled,
    left_x,
    left_y,
    right_enabled,
    right_x,
    right_y,
    protect_kbm,
    controller_wake,
)


def stick_configs() -> dict[str, StickConfig]:
    """Gets the config the current options describe for each stick."""

    def radial(enabled: BoolOption, inner: SliderOption, outer: SliderOption) -> StickConfig:
        return Radial(inner.value / 100, outer.value / 100) if enabled.value else None

    def axial(enabled: BoolOption, x: SliderOption, y: SliderOption) -> StickConfig:
        return Axial(x.value / 100, y.value / 100) if enabled.value else None

    match mode.value:
        case "Radial":
            return {
                "left": radial(radial_left_enabled, radial_left_inner, radial_left_outer),
                "right": radial(radial_right_enabled, radial_right_inner, radial_right_outer),
            }
        case "Axial":
            return {
                "left": axial(left_enabled, left_x, left_y),
                "right": axial(right_enabled, right_x, right_y),
            }
        case _:
            return {}


def kbm_threshold() -> float | None:
    """Gets how far to move a stick to take over from keyboard and mouse, if set to."""
    return controller_wake.value / 100 if protect_kbm.value else None


def _clean(option: ValueOption[Any], value: Any) -> Any:
    """Converts a saved value to one valid for the given option, using the default if it can't."""
    match option:
        case BoolOption() if isinstance(value, bool):
            return value
        case SpinnerOption() if value in option.choices:
            return value
        case SliderOption() if (
            isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        ):
            return round(min(max(value, option.min_value), option.max_value))
        case _:
            return option.default_value


def _read(path: Path) -> dict[str, Any] | None:
    """Reads a settings file, returning None if there is none, or it's unusable."""
    try:
        with path.open(encoding="utf-8-sig") as file:
            data = json.load(file)
        if isinstance(data, dict):
            return data
        reason = "not a json object"
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError) as ex:
        reason = str(ex)

    # We'll overwrite this file next time we save, so keep a copy in case it's repairable
    backup = path.with_suffix(".json.bak")
    try:
        shutil.copyfile(path, backup)
    except OSError:
        backup = None
    logging.warning(
        f"[Controller Deadzone] Using default settings, couldn't read {path.name} ({reason})."
        + (f" Kept a copy as {backup.name}." if backup else ""),
    )
    return None


class DeadzoneMod(Mod):
    """Customizes how settings are loaded and displayed."""

    def load_settings(self) -> None:  # noqa: D102
        data = _read(SETTINGS_FILE)
        if data is None and not SETTINGS_FILE.exists():
            data = next((old for path in LEGACY_SETTINGS_FILES if (old := _read(path))), None)
        if data is None:
            return

        saved = data.get("options")
        if isinstance(saved, dict):
            # Before 2.5, this was two bools
            if mode.identifier not in saved and ("axial_mode" in saved or "radial_mode" in saved):
                saved[mode.identifier] = (
                    AXIAL
                    if saved.get("axial_mode") is True
                    else OFF
                    if saved.get("radial_mode") is False
                    else RADIAL
                )
            for option in self.options:
                if option.identifier in saved and isinstance(option, ValueOption):
                    option.value = _clean(option, saved[option.identifier])

        if self.auto_enable and data.get("enabled") is True:
            self.enable()

    def iter_display_options(self) -> Iterator[BaseOption]:  # noqa: D102
        yield mode
        yield NestedOption(
            "radial_settings",
            [
                GroupedOption(
                    "Left Stick",
                    [radial_left_enabled, radial_left_inner, radial_left_outer],
                ),
                GroupedOption(
                    "Right Stick",
                    [radial_right_enabled, radial_right_inner, radial_right_outer],
                ),
            ],
            display_name="Radial Settings",
            description="Settings used when the deadzone type is Radial.",
        )
        yield NestedOption(
            "axial_settings",
            [
                GroupedOption("Left Stick", [left_enabled, left_x, left_y]),
                GroupedOption("Right Stick", [right_enabled, right_x, right_y]),
            ],
            display_name="Axial Settings",
            description="Settings used when the deadzone type is Axial.",
        )
        yield NestedOption(
            "kbm_settings",
            [protect_kbm, controller_wake],
            display_name="Keyboard & Mouse Settings",
            description="Settings for switching between devices. Used when the type is Radial.",
        )
        # On its own page since the menu only redraws values when changing pages. This way it always
        # shows the right ones, and doubles as a confirmation.
        yield NestedOption(
            "reset_page",
            [
                ButtonOption(
                    "reset_defaults",
                    display_name="Reset All Settings",
                    description="Applies immediately. Go back to see the default settings.",
                    on_press=lambda _: self.reset_settings(),
                ),
            ],
            display_name="Reset to Defaults",
            description="Reset all of this mod's settings.",
        )

    def reset_settings(self) -> None:
        """Resets all options to their defaults."""
        # All settings share the same refresh. Apply the complete snapshot once.
        for option in ALL_OPTIONS:
            object.__setattr__(option, "value", option.default_value)
        if self.is_enabled:
            self.on_enable()
        self.save_settings()


def on_any_change(options: Sequence[ValueOption[Any]], callback: Callable[[], None]) -> None:
    """Runs a callback after any of the given options change while the mod is enabled."""

    def on_change(option: ValueOption[Any], value: Any) -> None:
        # We get called before the value updates, but may update it ourselves without recursing
        option.value = value
        callback()

    for option in options:
        option.on_change_while_enabled = on_change
