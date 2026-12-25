# Controller Deadzone Control 2.6.1

Adjusts the deadzone of each controller stick in Borderlands 2 and Borderlands: The Pre-Sequel.

## Install

You need the [Willow2 Mod Manager](https://bl-sdk.github.io/willow2-mod-db/) for your game.

1. Close the game.
2. If you have an older version, delete the `ControllerDeadzone` folder and `ControllerDeadzone.sdkmod` from `sdk_mods`, whichever you have. Your settings are stored separately and are kept.
3. Download **one** of these from the [Releases page](https://github.com/PeytonBlakeslee/ControllerDeadzone/releases). Both contain the same mod:
   - **`ControllerDeadzone.sdkmod`** (recommended): put the file in the game's `sdk_mods` folder. Do not unzip it.
   - **ZIP**, the folder version: extract it into `sdk_mods`, so that `sdk_mods/ControllerDeadzone/__init__.py` exists.
4. Start the game and open the Mods menu. Enable Controller Deadzone Control if it isn't already.

Do not install both: the game would only load the folder. Versions before 2.6.0 only come as a ZIP. GitHub's own "Source code" downloads can't be installed.

To uninstall, close the game and delete `ControllerDeadzone.sdkmod` or the `ControllerDeadzone` folder from `sdk_mods`.

## Settings

Changes apply immediately. Disabling the mod restores the game's own values.

| Setting | Default | What it does |
| --- | --- | --- |
| Deadzone Type | Radial | **Radial** is a circle around the center. **Axial** has separate horizontal and vertical values. **Off** uses the game's own deadzones. |

**Radial Settings**, for each stick:

| Setting | Default | What it does |
| --- | --- | --- |
| Enabled | On | When off, the stick uses the game's own deadzones. |
| Inner Deadzone | 10% | How far to move the stick before it does anything. 100% disables the stick. |
| Outer Limit | 100% | How far to move the stick to reach full speed. Has no effect if not above the inner deadzone. |

**Axial Settings**, for each stick:

| Setting | Default | What it does |
| --- | --- | --- |
| Enabled | On | When off, the stick uses the game's own deadzones. |
| Horizontal / Vertical Deadzone | 10% | How far to move the stick in that direction before it does anything. 100% disables the direction. |

**Keyboard & Mouse Settings**, only used by the radial type:

| Setting | Default | What it does |
| --- | --- | --- |
| Keyboard & Mouse Priority | On | While you use the keyboard and mouse, only switch back once a stick moves past the Controller Wake distance. |
| Controller Wake | 15% | That distance. Has no effect if below the inner deadzone. |

**Reset to Defaults** opens a page with a button to reset everything.

## Which values should I use?

- **Drift:** raise the inner deadzone until the camera stops moving by itself, then add 2-3%.
- **Slow or unresponsive aiming:** lower the inner deadzone.
- **Can't sprint or turn at full speed:** lower the outer limit to 90-95%.

## If something goes wrong

- **The mod isn't in the menu, or it's still the old version:** make sure `sdk_mods` contains either `ControllerDeadzone.sdkmod` or the `ControllerDeadzone` folder, and only one of them.
- **Settings were reset:** the settings file was damaged. A copy is kept as `sdk_mods/settings/ControllerDeadzone.json.bak`.
- **The sticks still feel wrong:** set the type to Off to compare. Steam Input and controller software can add their own deadzones before the game sees anything.
- **Anything else:** [Report it](https://github.com/PeytonBlakeslee/ControllerDeadzone/issues) with the game, what you did, whether you were alone or in co-op, and the matching lines from `Binaries/Win32/Plugins/unrealsdk.log`. Remove personal names and paths first.

## Compatibility

Borderlands 2 and Borderlands: The Pre-Sequel on Windows, in single player. It only changes your own input. Co-op is untested. It works together with Controller Manager and OmniMovement. Proton and Wine are untested.
