"""
Stick response engine: native DeadZone fields plus, in radial mode, one pass per input frame.

How the game handles a stick event (WillowPlayerInput's native InputAxis, identical in BL2 and TPS):

    if 0 < row.DeadZone < 1:  value = sign(value) * max(0, |value| - DeadZone) / (1 - DeadZone)
    if value != 0:            bUsingGamepad = True
    accumulator += value * row.Speed * row.InvertMultiplier * (-1 if remapped inverted)

`row` is an entry of a shared InputDeviceDefinition, and `accumulator` is whichever PlayerInput field
the active controller layout routes that axis to (aStrafe, aBaseY, aTurn, aLookUp). PlayerInput then
copies the accumulators to the RawJoy* fields and calls PreProcessInput, before anything uses them.

Axial mode therefore only needs the DeadZone fields set. Nothing runs while you play.

Radial mode needs both axes at once, so it runs at PreProcessInput, where the physical stick position
can be recovered exactly from the accumulators. A resting stick is "gated": its native DeadZone is
raised to just inside the radial one, so drift never reaches the game or makes it think the
controller is in use. Leaving the radial deadzone opens the gate (DeadZone 0) for full precision.

Code which runs every frame reads and writes the fields of the PlayerInput where the SDK says they are
stored, since going through the SDK is many times slower. Each field is compared with the SDK's answer
first, and uses `_get_field`/`_set_field` instead if it's not what we expect.

By the next frame the game has pushed all of this out of the CPU's caches, so what a frame costs is
mostly how many different objects and functions it touches, not how much it calculates. That's why
`fast_frame` handles the usual cases itself, with as few of them as possible. `RadialStick.run` handles
every case, and is what defines the correct result.
"""

from __future__ import annotations

import ctypes
from dataclasses import dataclass, field
from itertools import chain
from math import copysign, hypot, sqrt
from typing import TYPE_CHECKING, Any, NamedTuple

from unrealsdk import logging
from unrealsdk.unreal import UObject, WeakPointer

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

STICK_AXES = {
    "left": ("XboxTypeS_LeftX", "XboxTypeS_LeftY"),
    "right": ("XboxTypeS_RightX", "XboxTypeS_RightY"),
}
STICK_KEYS = frozenset(key for pair in STICK_AXES.values() for key in pair)

# EAxisParameter -> (accumulator, the copy PlayerInput takes of it before PreProcessInput)
ACCUMULATORS = {
    0: ("aBaseX", None),
    1: ("aBaseY", "RawJoyUp"),
    5: ("aForward", None),
    6: ("aTurn", "RawJoyLookRight"),
    7: ("aStrafe", "RawJoyRight"),
    9: ("aLookUp", "RawJoyLookUp"),
}

# The game skips DeadZone entirely at 1.0, so this is the highest useful value
MAX_DEADZONE = 0.999
# Fraction of the inner deadzone used as the per-axis gate. Must stay below 1/sqrt(2), so that a
# stick outside of the radial deadzone always gets at least one axis through the gate.
GATE_FRACTION = 0.7
# Input frames to wait after moving a gate before closing it again. Opening is always immediate.
GATE_HOLD_FRAMES = 30
# Anything smaller is float error from summing keyboard and stick input
EPSILON = 1e-4
# The fields we use are all part of one object, so if they're further apart something's wrong
MOST_BYTES = 0x4000
NO_KEYS = (0.0, 0.0)


class Axial(NamedTuple):
    """Independent deadzones per axis, 0-1."""

    x: float
    y: float


class Radial(NamedTuple):
    """A circular deadzone, and the radius at which output reaches 100%, 0-1."""

    inner: float
    outer: float


type StickConfig = Axial | Radial | None


def radial_factor(x: float, y: float, inner: float, outer: float) -> float:
    """Gets what to multiply a stick position by to apply a radial deadzone."""
    radius = hypot(x, y)
    if radius <= inner:
        return 0.0
    if outer <= inner:
        outer = 1.0
    if radius >= outer:
        return 1.0 / radius
    return (radius - inner) / ((outer - inner) * radius)


class SdkValue:
    """Reads and writes a field through the SDK, for when we can't access its memory."""

    __slots__ = ("_owner", "_prop")

    def __init__(self, pi: UObject, prop: Any) -> None:
        self._owner = WeakPointer(pi)
        self._prop = prop

    @property
    def value(self) -> Any:
        """The field's current value."""
        return self._owner()._get_field(self._prop)  # type: ignore

    @value.setter
    def value(self, value: float) -> None:
        self._owner()._set_field(self._prop, value)  # type: ignore


def float_field(pi: UObject, prop: Any) -> Any:
    """Gets something whose `value` is a float field. Only valid as long as the object exists."""
    try:
        if prop.Class.Name == "FloatProperty" and prop.ArrayDim == 1 and prop.Offset_Internal > 0:
            stored = ctypes.c_float.from_address(pi._get_address() + prop.Offset_Internal)
            if stored.value == pi._get_field(prop):
                return stored
    except AttributeError:
        pass
    return SdkValue(pi, prop)


class UsingGamepad:
    """Reads bUsingGamepad."""

    __slots__ = ("_flags", "_mask")

    def __init__(self, pi: UObject) -> None:
        prop = pi.Class._find_prop("bUsingGamepad")
        self._flags: Any = SdkValue(pi, prop)
        self._mask = 1
        try:
            if prop.Class.Name == "BoolProperty" and prop.Offset_Internal > 0:
                flags = ctypes.c_uint32.from_address(pi._get_address() + prop.Offset_Internal)
                if (flags.value & prop.FieldMask != 0) == pi._get_field(prop):
                    self._flags, self._mask = flags, prop.FieldMask
        except AttributeError:
            pass

    def read(self) -> bool:
        """Gets the current value."""
        return self._flags.value & self._mask != 0


class ArrayHeader(ctypes.Structure):
    """The engine's TArray."""

    _fields_ = (("data", ctypes.c_size_t), ("count", ctypes.c_int32), ("max", ctypes.c_int32))


class HeldKeys:
    """Works out what the keys being held add to a pair of accumulators."""

    __slots__ = ("_count", "_data", "_header", "_held", "_known", "_names", "_stored", "_total", "_x", "_y")

    NAME_SIZE = 8
    # More than anyone can hold, so if there are more we're not looking at the right thing
    MOST = 128
    REMEMBERED = 64

    def __init__(
        self,
        pi: UObject,
        prop: Any,
        keys_x: Mapping[str, float],
        keys_y: Mapping[str, float],
    ) -> None:
        self._names = SdkValue(pi, prop)
        self._x, self._y = keys_x, keys_y
        # Held names, as stored -> what they add. Holding the same ones needs no strings.
        self._known: dict[bytes, tuple[float, float]] = {}
        # The array we last looked at, and what was in it
        self._data = self._count = 0
        self._stored: Any = None
        self._held = b""
        self._total = (0.0, 0.0)
        self._header: ArrayHeader | None = None
        try:
            if (
                prop.Class.Name == "ArrayProperty"
                and prop.Inner.Class.Name == "NameProperty"
                and prop.Inner.ElementSize == self.NAME_SIZE
                and prop.Offset_Internal > 0
            ):
                header = ArrayHeader.from_address(pi._get_address() + prop.Offset_Internal)
                if header.count == len(pi._get_field(prop)):
                    self._header = header
        except AttributeError:
            pass

    def _add_up(self) -> tuple[float, float]:
        x = y = 0.0
        for key in self._names.value:
            name = str(key)
            x += self._x.get(name, 0.0)
            y += self._y.get(name, 0.0)
        return x, y

    def read(self) -> tuple[float, float]:
        """Gets what the currently held keys add to the x and y accumulators."""
        header = self._header
        if header is None:
            return self._add_up()
        count = header.count
        if count == 0:
            return 0.0, 0.0
        data = header.data
        if data != self._data or count != self._count:
            if not 0 < count <= self.MOST or not data:
                return self._add_up()
            self._stored = (ctypes.c_char * (count * self.NAME_SIZE)).from_address(data)
            self._data, self._count = data, count
        held = self._stored.raw
        if held != self._held:
            total = self._known.get(held)
            if total is None:
                if len(self._known) >= self.REMEMBERED:
                    self._known.clear()
                total = self._known[held] = self._add_up()
            self._held, self._total = held, total
        return self._total


class ObjectOwner:
    """
    Checks if an SDK object is the one at a known address, without calling the SDK.

    An SDK object starts with the address it's for, straight after Python's own header. We only look
    at that in objects we've been given, so it's always there to read, and only believe it if it said
    the right thing about an object whose address we know.
    """

    __slots__ = ("_address", "_seen")

    HEADER_SIZE = object.__basicsize__
    # Objects are created anew for each call, but usually in one of the same few places
    REMEMBERED = 64

    def __init__(self, obj: UObject) -> None:
        self._address = obj._get_address()
        self._seen: dict[int, memoryview] | None = {}
        if type(obj).__basicsize__ < self.HEADER_SIZE + ctypes.sizeof(ctypes.c_size_t) or not self.matches(obj):
            self._seen = None

    def matches(self, obj: UObject) -> bool:
        """Checks if this is certainly the object. If it returns False, ask the SDK."""
        seen = self._seen
        if seen is None:
            return False
        place = id(obj)
        try:
            return seen[place][0] == self._address
        except KeyError:
            pass
        if len(seen) >= self.REMEMBERED:
            seen.clear()
        stored = (ctypes.c_char * ctypes.sizeof(ctypes.c_size_t)).from_address(place + self.HEADER_SIZE)
        view = seen[place] = memoryview(stored).cast("B").cast("N")
        return view[0] == self._address


class NativeField:
    """A float on a shared input device definition, which we can overwrite and later restore."""

    __slots__ = ("_axis", "_count", "_data", "_device", "_header", "_index", "_name", "_original", "_stored", "_written")

    def __init__(self, device: UObject, index: int, name: str) -> None:
        self._device = WeakPointer(device)
        self._axis = str(device.Axes[index].AxisName)
        self._index = index
        self._name = name
        self._original: float | None = None
        self._written: float | None = None
        # The array it's in, where that was when we looked, and the field's own memory. Moving a gate
        # through the SDK takes as long as many whole frames.
        self._header: ArrayHeader | None = None
        self._data = 0
        self._stored: Any = None
        try:
            prop = device.Class._find_prop("Axes")
            row, inner = prop.Inner, prop.Inner.Struct._find_prop(name)
            if (
                prop.Class.Name == "ArrayProperty"
                and prop.Offset_Internal > 0
                and row.Class.Name == "StructProperty"
                and inner.Class.Name == "FloatProperty"
                and inner.ArrayDim == 1
                and 0 <= inner.Offset_Internal <= row.ElementSize - 4
            ):
                header = ArrayHeader.from_address(device._get_address() + prop.Offset_Internal)
                if header.data and header.count == len(device.Axes) > index:
                    stored = ctypes.c_float.from_address(
                        header.data + index * row.ElementSize + inner.Offset_Internal,
                    )
                    if stored.value == getattr(device.Axes[index], name):
                        self._header, self._data, self._stored = header, header.data, stored
                        self._count = header.count
        except (AttributeError, TypeError, ValueError):
            pass

    def _memory(self) -> Any | None:
        """Gets the field's memory, or None if we have to go through the SDK."""
        header = self._header
        if (
            header is None
            or self._device() is None
            or header.data != self._data
            or header.count != self._count
        ):
            return None
        return self._stored

    def _row(self) -> Any | None:
        device = self._device()
        if device is not None and self._index < len(device.Axes):
            row = device.Axes[self._index]
            if str(row.AxisName) == self._axis:
                return row
        return None

    def original(self) -> float:
        """Gets the value the field has without us."""
        current = getattr(self._row(), self._name)
        if self._original is not None and current == self._written:
            return self._original
        return current

    def write(self, value: float) -> None:
        """Overwrites the field."""
        # If something else changed the field since our last write, theirs is what to restore
        stored = self._memory()
        if stored is not None:
            current = stored.value
            if self._original is None or current != self._written:
                self._original = current
            stored.value = value
            self._written = stored.value
            return
        row = self._row()
        if row is None:
            raise RuntimeError("Input device axes changed during a deadzone update")
        current = getattr(row, self._name)
        if self._original is None or current != self._written:
            self._original = current
        setattr(row, self._name, value)
        # Read back, since the field only holds a 32 bit float
        self._written = getattr(row, self._name)

    def restore(self) -> None:
        """Puts the original value back, unless something else has changed the field since."""
        if self._original is None:
            return
        row = self._row()
        device = self._device()
        if row is None and device is not None:
            matches = [r for r in device.Axes if str(r.AxisName) == self._axis]
            if len(matches) == 1:
                row = matches[0]
        if row is not None and getattr(row, self._name) == self._written:
            setattr(row, self._name, self._original)
        self._original = self._written = None


@dataclass(slots=True)
class Axis:
    """A physical stick axis, as routed by the active controller layout."""

    device: UObject
    index: int
    accumulator: str | None
    # The properties of the accumulator and its copy
    accumulator_prop: Any
    raw_copy_prop: Any
    # What a full deflection adds to the accumulator, or 0 if it's not a fixed amount
    scale: float
    # Keyboard keys feeding the same accumulator, and how much each adds while held
    keys: dict[str, float] = field(default_factory=dict[str, float])


@dataclass(slots=True)
class RadialStick:
    """Per-frame state of a stick using a radial deadzone."""

    x: Axis
    y: Axis
    # The accumulators and their copies, on the current PlayerInput
    in_x: Any
    in_y: Any
    copy_x: Any
    copy_y: Any
    # None if no keys feed them
    held_keys: HeldKeys | None
    gate_fields: tuple[NativeField, NativeField]
    inner: float
    outer: float
    # Gates to use while resting, with the controller and with keyboard/mouse in use
    pad_gate: float
    kbm_gate: float
    # Current native DeadZone
    gate: float
    hold: int = 0
    # The value of bUsingGamepad with which there's nothing to do while the stick is at rest, if any
    settled: bool | None = None
    # What each accumulator can hold from at most one key, with nothing from the stick
    rest_x: frozenset[float] = field(init=False)
    rest_y: frozenset[float] = field(init=False)

    def __post_init__(self) -> None:
        self.rest_x = frozenset((0.0, *self.x.keys.values()))
        self.rest_y = frozenset((0.0, *self.y.keys.values()))

    def move_gate(self, gate: float) -> None:
        """Changes the native DeadZone of both axes."""
        for gate_field in self.gate_fields:
            gate_field.write(gate)
        self.gate = gate
        self.settled = None
        self.hold = GATE_HOLD_FRAMES

    def run(self, using_pad: bool, in_x: float, in_y: float) -> None:
        """Filters this stick's part of the current input frame, given what's in its accumulators."""
        # Playing on keyboard and mouse with the stick at rest, so there's nothing to filter. This
        # avoids reading PressedKeys on every frame you walk.
        if (
            not using_pad
            and self.gate == self.kbm_gate
            and in_x in self.rest_x
            and in_y in self.rest_y
        ):
            return

        x = y = key_x = key_y = 0.0
        active = False
        gate = self.gate

        if in_x or in_y:
            # Held keys add to the same accumulators, but aren't ours to filter
            if self.held_keys is not None:
                key_x, key_y = self.held_keys.read()

            # Undo the native scaling to get the physical position
            x = (in_x - key_x) / self.x.scale
            y = (in_y - key_y) / self.y.scale
            x = copysign(abs(x) * (1.0 - gate) + gate, x) if abs(x) > EPSILON else 0.0
            y = copysign(abs(y) * (1.0 - gate) + gate, y) if abs(y) > EPSILON else 0.0

            # An axis the gate stopped may be anywhere up to it, assume the worst so we never open late
            active = bool(x or y) and hypot(x or gate, y or gate) > self.inner

        target = 0.0 if active else self.pad_gate if using_pad else self.kbm_gate
        if target != gate and (active or not self.hold):
            self.move_gate(target)
        elif self.hold:
            self.hold -= 1

        if x or y:
            factor = radial_factor(x, y, self.inner, self.outer)
            new = x * factor * self.x.scale + key_x
            if abs(new - in_x) > EPSILON:
                self.in_x.value = new
                if self.copy_x is not None:
                    self.copy_x.value = new
            new = y * factor * self.y.scale + key_y
            if abs(new - in_y) > EPSILON:
                self.in_y.value = new
                if self.copy_y is not None:
                    self.copy_y.value = new


def fast_frame(sticks: list[RadialStick], using_gamepad: UsingGamepad) -> Callable[[], None] | None:
    """
    Creates a shortcut for calling `run` on each stick, which gives the same results.

    It handles sticks which are at rest behind their gate, or in use with their gate open. Anything
    else, such as a gate which has to move, is left to `run`.

    Returns:
        The function to call each frame, or None if we can't access all fields directly.
    """
    flags_field = using_gamepad._flags  # noqa: SLF001
    if not isinstance(flags_field, ctypes.c_uint32):
        return None
    flags_address = ctypes.addressof(flags_field)
    addresses = [flags_address]
    for stick in sticks:
        for value in (stick.in_x, stick.in_y, stick.copy_x, stick.copy_y):
            if value is None:
                continue
            if not isinstance(value, ctypes.c_float):
                return None
            addresses.append(ctypes.addressof(value))
        if stick.held_keys is not None:
            header = stick.held_keys._header  # noqa: SLF001
            if header is None:
                return None
            addresses.append(ctypes.addressof(header) + ArrayHeader.count.offset)

    # These are all fields of one object, so view it as an array of floats, and one of integers
    start = min(addresses)
    size = max(addresses) + 4 - start
    if size > MOST_BYTES or any((address - start) % 4 for address in addresses):
        return None
    view = memoryview((ctypes.c_char * size).from_address(start)).cast("B")
    floats, ints = view.cast("f"), view.cast("I")

    def index(value: Any, offset: int = 0) -> int:
        return (ctypes.addressof(value) + offset - start) // 4

    flags, mask = index(flags_field), using_gamepad._mask  # noqa: SLF001
    entries: list[tuple[int, int, RadialStick, tuple[Any, ...]]] = []
    for stick in sticks:
        keys = stick.held_keys
        outer = stick.outer if stick.outer > stick.inner else 1.0
        slope = 1.0 / (outer - stick.inner)
        in_use = (
            stick.x.scale**-2,
            stick.y.scale**-2,
            stick.inner,
            outer,
            slope,
            slope * stick.inner,
            None if stick.copy_x is None else index(stick.copy_x),
            None if stick.copy_y is None else index(stick.copy_y),
            None if keys is None else index(keys._header, ArrayHeader.count.offset),  # noqa: SLF001
        )
        entries.append((index(stick.in_x), index(stick.in_y), stick, in_use))
    all_sticks = tuple(entries)

    def frame() -> None:
        using_pad = ints[flags] & mask != 0
        for at_x, at_y, stick, in_use in all_sticks:
            in_x = floats[at_x]
            in_y = floats[at_y]

            if not (in_x or in_y):
                if stick.settled is not using_pad:
                    stick.run(using_pad, in_x, in_y)
                    if not stick.hold and stick.gate == (
                        stick.pad_gate if using_pad else stick.kbm_gate
                    ):
                        stick.settled = using_pad
                continue
            if stick.gate:
                stick.run(using_pad, in_x, in_y)
                continue

            # With the gate open the native scaling is linear, so there's no need to undo it: both
            # axes just get multiplied by the same factor
            per_x, per_y, inner, outer, slope, offset, at_copy_x, at_copy_y, at_keys = in_use
            radius = sqrt(in_x * in_x * per_x + in_y * in_y * per_y)
            if radius <= inner or (
                at_keys is not None and ints[at_keys] and stick.held_keys.read() != NO_KEYS  # type: ignore
            ):
                stick.run(using_pad, in_x, in_y)
                continue

            if stick.hold:
                stick.hold -= 1
            factor = slope - offset / radius if radius < outer else 1.0 / radius

            new = in_x * factor
            if not -EPSILON <= new - in_x <= EPSILON:
                floats[at_x] = new
                if at_copy_x is not None:
                    floats[at_copy_x] = new
            new = in_y * factor
            if not -EPSILON <= new - in_y <= EPSILON:
                floats[at_y] = new
                if at_copy_y is not None:
                    floats[at_copy_y] = new

    return frame


def read_axes(pi: UObject) -> dict[str, Axis]:
    """Reads which physical stick axis does what from the game's live binding table."""
    # The table stores the routing after applying the controller layout (Southpaw etc.) as a pointer
    # to the accumulator, so turn the accumulators we know about back into addresses
    base = pi._get_address()
    props: dict[str | None, Any] = {None: None}
    for name in chain.from_iterable(ACCUMULATORS.values()):
        if name is not None:
            props[name] = pi.Class._find_prop(name)
    addresses = {
        (base + props[names[0]].Offset_Internal) & 0xFFFFFFFF: names for names in ACCUMULATORS.values()
    }

    axes: dict[str, Axis] = {}
    keys: dict[str, dict[str, float]] = {}
    for binding in pi.Axes:
        handler = binding.InputDeviceHandler
        device, index = handler.SourceDevice, handler.SourceIndex
        if device is None or not 0 <= index < len(device.Axes):
            continue
        row = device.Axes[index]
        name = str(binding.AxisName)

        try:
            names = addresses.get(binding.ParameterPtr.Dummy & 0xFFFFFFFF)
        except AttributeError:
            # If the SDK can't read the pointer, the definition is still right for unremapped axes
            names = ACCUMULATORS.get(int(row.AxisParameter)) if name == str(row.AxisName) else None
        accumulator, raw_copy = names or (None, None)

        scale = 0.0
        # Absolute axes are multiplied by the frame time, so don't have a constant scale
        if row.AbsoluteAxis == 0:
            scale = row.InvertMultiplier * (-1.0 if binding.bIsRemappedInverted else 1.0)

        if name in STICK_KEYS:
            axes[name] = Axis(
                device,
                index,
                accumulator,
                props[accumulator],
                props[raw_copy],
                scale,
            )
        elif accumulator is not None:
            keys.setdefault(accumulator, {})[name] = scale * row.Speed

    for axis in axes.values():
        if axis.accumulator is not None:
            axis.keys = keys.get(axis.accumulator, {})
    return axes


class StickEngine:
    """Applies stick configs to the local player's input."""

    def __init__(self) -> None:
        self.radial_sticks: list[RadialStick] = []
        # Sticks which wanted a radial deadzone, but whose layout only allows for an axial one
        self.approximated: list[str] = []
        # Address of the PlayerInput we last applied to
        self.owner: int = 0
        self._owner_check: ObjectOwner | None = None
        self._using_gamepad: UsingGamepad | None = None
        # None if some field can't be accessed directly
        self.fast: Callable[[], None] | None = None
        self._fields: dict[tuple[int, int, str], NativeField] = {}

    def _get_field(self, axis: Axis, name: str) -> NativeField:
        key = (axis.device._get_address(), axis.index, name)
        native = self._fields.get(key)
        if native is None:
            native = self._fields[key] = NativeField(axis.device, axis.index, name)
        return native

    def apply(
        self,
        pi: UObject,
        configs: Mapping[str, StickConfig],
        kbm_threshold: float | None,
    ) -> None:
        """
        (Re)applies the given configs. Call when settings or the game's bindings change.

        Args:
            pi: The local player's WillowPlayerInput.
            configs: The config to use for each stick. Sticks set to None are left unmodified.
            kbm_threshold: How far to move a stick to take over from the keyboard and mouse, or None
                           to not treat them specially.
        """
        # Retire moved rows before a new layout captures their modified values.
        if any(native._row() is None for native in self._fields.values()):
            self.release()
        self.owner = pi._get_address()
        self._owner_check = ObjectOwner(pi)
        self.radial_sticks = []
        self.approximated = []
        self.fast = None

        self._using_gamepad = UsingGamepad(pi)
        pressed_keys_prop = pi.Class._find_prop("PressedKeys")
        axes = read_axes(pi)
        targets = [axis.accumulator for axis in axes.values()]
        wanted: dict[NativeField, float] = {}

        for stick, config in configs.items():
            if config is None:
                continue
            pair = [axes[key] for key in STICK_AXES[stick] if key in axes]
            if len(pair) != 2:  # noqa: PLR2004
                continue

            if isinstance(config, Radial) and config.inner < 1:
                for axis in pair:
                    axis.scale *= self._get_field(axis, "Speed").original()

                if all(
                    axis.scale and axis.accumulator and targets.count(axis.accumulator) == 1
                    for axis in pair
                ):
                    pad_gate = config.inner * GATE_FRACTION
                    kbm_gate = (
                        pad_gate
                        if kbm_threshold is None
                        else max(pad_gate, kbm_threshold)
                    )
                    gate_x, gate_y = (self._get_field(axis, "DeadZone") for axis in pair)
                    gate = pad_gate if pi.bUsingGamepad else kbm_gate
                    wanted[gate_x] = wanted[gate_y] = gate
                    axis_x, axis_y = pair
                    self.radial_sticks.append(
                        RadialStick(
                            axis_x,
                            axis_y,
                            in_x=float_field(pi, axis_x.accumulator_prop),
                            in_y=float_field(pi, axis_y.accumulator_prop),
                            copy_x=axis_x.raw_copy_prop and float_field(pi, axis_x.raw_copy_prop),
                            copy_y=axis_y.raw_copy_prop and float_field(pi, axis_y.raw_copy_prop),
                            held_keys=(
                                HeldKeys(pi, pressed_keys_prop, axis_x.keys, axis_y.keys)
                                if axis_x.keys or axis_y.keys
                                else None
                            ),
                            gate_fields=(gate_x, gate_y),
                            inner=config.inner,
                            outer=config.outer,
                            pad_gate=pad_gate,
                            kbm_gate=kbm_gate,
                            gate=gate,
                        ),
                    )
                    continue
                self.approximated.append(stick)

            deadzones = (
                config if isinstance(config, Axial) else (config.inner, config.inner)
            )
            for axis, deadzone in zip(pair, deadzones, strict=True):
                wanted[self._get_field(axis, "DeadZone")] = min(deadzone, MAX_DEADZONE)
                if deadzone >= 1:
                    wanted[self._get_field(axis, "Speed")] = 0.0

        for native in self._fields.values():
            if native in wanted:
                native.write(wanted[native])
            else:
                native.restore()

        if self.radial_sticks:
            self.fast = fast_frame(self.radial_sticks, self._using_gamepad)

    def owns(self, pi: UObject) -> bool:
        """Checks if this is the PlayerInput we last applied to."""
        check = self._owner_check
        return check is not None and (check.matches(pi) or pi._get_address() == self.owner)

    def run_frame(self) -> None:
        """
        Applies radial deadzones to the current input frame. Call before PreProcessInput.

        Only while the PlayerInput we last applied to exists, i.e. from one of its own functions.
        """
        if self.fast is not None:
            self.fast()
            return
        if self._using_gamepad is None:
            return
        using_pad = self._using_gamepad.read()
        for stick in self.radial_sticks:
            stick.run(using_pad, stick.in_x.value, stick.in_y.value)

    def release(self) -> None:
        """Restores everything we changed."""
        self.radial_sticks = []
        self.approximated = []
        self._using_gamepad = None
        self.fast = None
        self._owner_check = None
        self.owner = 0
        for native in self._fields.values():
            try:
                native.restore()
            except Exception as exc:
                logging.warning(f"[Controller Deadzone] Could not restore one axis field: {exc}")
        self._fields.clear()
