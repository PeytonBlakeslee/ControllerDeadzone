![Controller Deadzone Control](assets/banner.svg)

Adjusts the deadzone of each controller stick in Borderlands 2 and Borderlands: The Pre-Sequel.

## Features

- **Radial** deadzones (default): a circle around the center, for smooth movement in every direction.
- **Axial** deadzones: separate horizontal and vertical values, like the base game.
- Separate settings for each stick, plus an outer limit for sticks that can't reach their edge.
- Stick drift no longer switches the game to controller prompts while you use the keyboard and mouse.
- Works with every controller layout, including Southpaw.

## Installation

You need the [Willow2 Mod Manager](https://bl-sdk.github.io/willow2-mod-db/) for your game.

1. Close the game.
2. Delete the `sdk_mods/ControllerDeadzone` folder if you have an older version. This matters: the game would keep loading that folder instead of the new file. Your settings are stored separately and are kept.
3. Download `ControllerDeadzone.sdkmod` from the [Releases page](https://github.com/PeytonBlakeslee/ControllerDeadzone/releases) and put it in the game's `sdk_mods` folder. Do not unzip it.
4. Start the game and open the Mods menu. Enable Controller Deadzone Control if it isn't already.

Versions before 2.6.0 are ZIP files instead; extract those into `sdk_mods`. GitHub's own "Source code" downloads can't be installed.

## Settings and help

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
