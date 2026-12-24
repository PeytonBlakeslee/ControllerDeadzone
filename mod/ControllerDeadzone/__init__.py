"""
Controller Deadzone Control: hooks, and the interface used by other mods.

See sticks.py for how deadzones are applied, and settings.py for the options.
"""

from __future__ import annotations

import traceback
from typing import TYPE_CHECKING, Any

from mods_base import build_mod, get_pc, hook
from unrealsdk import logging
from unrealsdk.hooks import Type

from . import settings
from .sticks import Axial, Radial, StickEngine

if TYPE_CHECKING:
    from unrealsdk.unreal import BoundFunction, UObject, WrappedStruct

PREFIX = "[Controller Deadzone]"

engine = StickEngine()
# If the per-frame filter raised, we use the closest thing the game does itself, until the user next
# changes a setting or re-enables the mod
filter_failed: bool = False


@hook(
    "WillowGame.WillowPlayerInput:PreProcessInput",
    Type.PRE,
    hook_identifier="ControllerDeadzoneControl:Radial",
)
def filter_input(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """Applies radial deadzones each input frame. Only enabled when there are some to apply."""
    global filter_failed
    try:
        if not engine.owns(obj):
            apply_settings(obj)
        engine.run_frame()
    except Exception:  # noqa: BLE001 - never leave input broken every frame
        filter_failed = True
        logging.error(f"{PREFIX} Radial deadzones failed, using axial ones instead.")
        logging.error(traceback.format_exc())
        apply_settings(obj)


@hook("WillowGame.WillowPlayerInput:SetupInputDevices", Type.POST)
@hook("WillowGame.WillowPlayerInput:InitInputSystem", Type.POST)
@hook(
    "WillowGame.WillowPlayerInput:PostChangeInputContext",
    Type.POST,
    hook_identifier="ControllerDeadzoneControl:Rebuild",
)
def bindings_changed(obj: UObject, _args: WrappedStruct, _ret: Any, _func: BoundFunction) -> None:
    """Reapplies settings after the game rebuilds its bindings, e.g. on changing the layout."""
    apply_settings(obj)


def apply_settings(pi: UObject | None = None) -> None:
    """
    Makes the game match the current settings.

    Args:
        pi: The player input to apply to. Defaults to the local player's.
    """
    if pi is None:
        pc = get_pc(possibly_loading=True)
        pi = None if pc is None else pc.PlayerInput
    if pi is None:
        # We'll be called again once it's created
        suspend()
        return

    configs = settings.stick_configs()
    if filter_failed:
        configs = {
            stick: Axial(config.inner, config.inner) if isinstance(config, Radial) else config
            for stick, config in configs.items()
        }

    try:
        engine.apply(pi, configs, settings.kbm_threshold())
    except Exception:  # noqa: BLE001 - restore everything rather than leaving it half applied
        logging.error(f"{PREFIX} Failed to apply deadzones, using the game's own instead.")
        logging.error(traceback.format_exc())
        suspend()
        return

    for stick in engine.approximated:
        logging.dev_warning(
            f"{PREFIX} The current controller layout doesn't support a radial deadzone on the"
            f" {stick} stick, using an axial one instead.",
        )

    if not engine.radial_sticks:
        filter_input.disable()
    elif not filter_input.get_active_count():
        filter_input.enable()


def settings_changed() -> None:
    """Applies the current settings after the user changed them."""
    global filter_failed
    filter_failed = False
    apply_settings()


def suspend() -> None:
    """Restores the game's own deadzones, until settings are next applied."""
    filter_input.disable()
    engine.release()


# ==================================================================================================
# Interface used by Controller Manager, avoid breaking changes


def notify_input_rebuilt(_pc: UObject | None = None, pi: UObject | None = None) -> bool:
    """Call after rebuilding bindings through something other than the game's own functions."""
    if mod.is_enabled:
        apply_settings(pi)
    return True


def notify_input_rebuild_failed(_pc: UObject | None = None, _pi: UObject | None = None) -> bool:
    """Call if bindings may be in a bad state, to suspend this mod until they're next rebuilt."""
    suspend()
    return True


# ==================================================================================================

settings.on_any_change(settings.ALL_OPTIONS, settings_changed)

mod = build_mod(
    cls=settings.DeadzoneMod,
    settings_file=settings.SETTINGS_FILE,
    options=settings.ALL_OPTIONS,
    # The per-frame hook is only enabled when needed
    hooks=[bindings_changed],
    commands=[],
    keybinds=[],
    on_enable=settings_changed,
    on_disable=suspend,
)
