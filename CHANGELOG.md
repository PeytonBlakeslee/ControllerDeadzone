# Changelog

## 2.6.1

Restore deadzones and speeds by axis when the input table changes. Reset to Defaults now applies every setting in one update.

## 2.6.0

Changes since 1.8.

A rewrite based on how the games handle controller input. Your settings are kept.

### Install
- Available as a single `ControllerDeadzone.sdkmod` file, or as a ZIP with the mod's folder. Use only one. **Delete the old `sdk_mods/ControllerDeadzone` folder first**, or the game may keep loading the old version.

### Fixed
- Stick drift inside a radial deadzone no longer makes the game think the controller is in use, which switched button prompts and devices.
- Radial deadzones work with every controller layout. Southpaw and others used to be unsupported.
- The radial deadzone still applies to the left stick while movement keys are held.
- A damaged settings file is backed up and replaced, instead of keeping the mod from saving.

### Changed
- The Pre-Sequel is fully supported.
- One **Deadzone Type** option replaces the two switches for radial and axial, and the option names are clearer.
- **Keyboard & Mouse Priority** only depends on how far the stick moves, and only affects the radial type.
- **Controller Wake** now defaults to 15% instead of 5%, which was below the default deadzone and so did nothing. A value you have already saved is kept.
- Radial deadzones run one short function per frame, axial ones nothing.

### Removed
- The optional C++ backend. It is no longer needed, and it could crash the game.

## 1.8

See the [release notes](https://github.com/PeytonBlakeslee/ControllerDeadzone/releases/tag/v1.8).
