![Controller Deadzone Control](assets/banner.svg)

[![Latest release](https://img.shields.io/github/v/release/PeytonBlakeslee/ControllerDeadzone?label=release)](https://github.com/PeytonBlakeslee/ControllerDeadzone/releases/latest) ![Games: Borderlands 2 and The Pre-Sequel](https://img.shields.io/badge/games-BL2%20%7C%20TPS-orange) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

Adjusts the deadzone of each controller stick in Borderlands 2 and Borderlands: The Pre-Sequel.

**[Download](https://github.com/PeytonBlakeslee/ControllerDeadzone/releases/latest)** · [Installation](#installation) · [User guide](mod/ControllerDeadzone/README.md) · [Report a problem](https://github.com/PeytonBlakeslee/ControllerDeadzone/issues)

## Features

- **Radial** deadzones (default): a circle around the center, for smooth movement in every direction.
- **Axial** deadzones: separate horizontal and vertical values, like the base game.
- Separate settings for each stick, plus an outer limit for sticks that can't reach their edge.
- Stick drift no longer switches the game to controller prompts while you use the keyboard and mouse.
- Works with every controller layout, including Southpaw.

## Installation

You need the [Willow2 Mod Manager](https://bl-sdk.github.io/willow2-mod-db/) for your game.

1. Close the game.
2. If you have an older version, delete the `ControllerDeadzone` folder and `ControllerDeadzone.sdkmod` from `sdk_mods`, whichever you have. Your settings are stored separately and are kept.
3. Download **one** of these from the [Releases page](https://github.com/PeytonBlakeslee/ControllerDeadzone/releases). Both contain the same mod:
   - **`ControllerDeadzone.sdkmod`** (recommended): put the file in the game's `sdk_mods` folder. Do not unzip it.
   - **ZIP**, the folder version: extract it into `sdk_mods`, so that `sdk_mods/ControllerDeadzone/__init__.py` exists.
4. Start the game and open the Mods menu. Enable Controller Deadzone Control if it isn't already.

Do not install both: the game would only load the folder. Versions before 2.6.0 only come as a ZIP. GitHub's own "Source code" downloads can't be installed.

## Main settings

| Setting | Default | What it does |
| --- | --- | --- |
| Deadzone Type | Radial | Radial, Axial, or Off for the game's own deadzones. |
| Inner Deadzone | 10% | How far to move the stick before it does anything. |
| Outer Limit | 100% | How far to move the stick to reach full speed. |
| Keyboard & Mouse Priority | On | Ignores stick drift while you use the keyboard and mouse. |
| Controller Wake | 15% | How far to move a stick to switch back to the controller. |

The [user guide](mod/ControllerDeadzone/README.md) explains every setting and what to do when something goes wrong.

## Compatibility

Borderlands 2 and Borderlands: The Pre-Sequel on Windows, in single player. It only changes your own input. Co-op is untested. It works together with Controller Manager and OmniMovement. Proton and Wine are untested.

## More

[User guide](mod/ControllerDeadzone/README.md) · [Changelog](CHANGELOG.md) · [Report a problem](https://github.com/PeytonBlakeslee/ControllerDeadzone/issues) · [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)

This is an unofficial mod, not affiliated with Gearbox or 2K.

<details>
<summary>Other mods for Borderlands 2 and The Pre-Sequel</summary>

- [Auto Pickup](https://github.com/PeytonBlakeslee/AutoPickup)
- [Controller Manager](https://github.com/PeytonBlakeslee/ControllerManager)
- [Loot Recovery](https://github.com/PeytonBlakeslee/LootRecovery)
- [No Warp Tunnel](https://github.com/PeytonBlakeslee/NoWarpTunnel)
- [OmniMovement](https://github.com/PeytonBlakeslee/OmniMovement)

</details>