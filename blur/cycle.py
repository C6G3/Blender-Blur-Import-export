"""Animations of the game (.cycle): where things are at every frame, seen from what they hang on.

A bone is called like a part of a 3D model (an element, "e_wing_top") or like a bone of a skeleton. It can have a rotation
(a quaternion x y z w), a position and a scale: one for the whole clip, or one at some of the frames, with straight lines in
between. Other kinds of values (colours and movements of effects, cameras) are read over.

The file is described in 26Viewer's docs/formats/blur.md. All 805 clips of the game are read to their last byte, and
what write() makes has the same poses (tools/check_cycles.py).
"""

import math
import struct
from dataclasses import dataclass, field

ROTATION, POSITION, SCALE = 0, 1, 2

VERSION, OLD_VERSION = 15, 14
MOST_FRAMES = 255        # in one block: their numbers in there are bytes
MOST_BYTES = 0xFFF0      # of a block: its size is a number of 16 bits
ROOT_HALF = math.sqrt(0.5)
NO_TRANSFORM = struct.pack("<10f", 0, 0, 0, 1, 0, 0, 0, 1, 1, 1)  # rotation, position, scale

# How values are stored, one list of channels for each: the first three don't change, the others have keys.
STILL_VECTOR, STILL_NUMBER, STILL_ROTATION, VECTOR, ROTATION32, NUMBER, ROTATION48, VECTOR16, VECTOR8 = range(9)


class CycleError(Exception):
    """The file isn't an animation of Blur, or can't be written."""


@dataclass
class Bone:
    name: str
    channels: dict = field(default_factory=dict)  # kind -> [(frame, value), ...], the first one at frame 0

    @property
    def moves(self):
        return any(len(keys) > 1 for keys in self.channels.values())


@dataclass
class Cycle:
    rate: float              # frames per second
    last: int                # number of the last frame, the first one is 0
    bones: list = field(default_factory=list)


def value_at(keys, frame, kind):
    """The value of a channel at a frame, between two keys as well."""
    for (before, first), (after, second) in zip(keys, keys[1:]):
        if frame >= after:
            continue
        if frame <= before:
            return first
        share = (frame - before) / (after - before)
        if kind == ROTATION and sum(a * b for a, b in zip(first, second)) < 0:
            second = tuple(-x for x in second)  # the same rotation, the short way round
        mixed = tuple(a + (b - a) * share for a, b in zip(first, second))
        if kind != ROTATION:
            return mixed
        length = math.sqrt(sum(x * x for x in mixed)) or 1.0
        return tuple(x / length for x in mixed)
    return keys[-1][1]


# ---- reading ---------------------------------------------------------------------------------

class _Reader:
    def __init__(self, data):
        self.data, self.at = data, 0

    def take(self, size):
        if size > len(self.data) - self.at:
            raise CycleError("the file is cut off")
        self.at += size
        return self.data[self.at - size:self.at]

    def get(self, form):
        return struct.unpack("<" + form, self.take(struct.calcsize("<" + form)))


def _rotation(bits, widths):
    """The three smaller parts of a quaternion are stored, and which one is the largest."""
    negative, largest = bits & 1, bits >> 1 & 3
    bits >>= 3
    out, widths = [0.0] * 4, list(widths)
    for i in range(4):
        if i != largest:
            width = widths.pop(0)
            most = (1 << width) - 1
            out[i] = ((bits & most) / most * 2 - 1) * ROOT_HALF
            bits >>= width
    out[largest] = math.sqrt(max(1 - sum(x * x for x in out), 0.0)) * (-1 if negative else 1)
    return tuple(out)


def _value(r, stored, limits):
    if stored in (STILL_VECTOR, VECTOR):
        return r.get("3f")
    if stored in (STILL_ROTATION, ROTATION48):
        high, middle, low = r.get("3H")
        return _rotation(high << 32 | middle << 16 | low, (15, 15, 15))
    if stored == ROTATION32:
        return _rotation(r.get("I")[0], (9, 10, 10))
    if stored in (VECTOR16, VECTOR8):
        shares, most = (r.get("3H"), 0xFFFF) if stored == VECTOR16 else (r.get("3B"), 0xFF)
        return tuple(least + size * share / most for least, size, share in zip(limits[:3], limits[3:], shares))
    return r.get("f")


def read(data):
    r = _Reader(data)
    version, _ = r.get("II")
    if version not in (VERSION, OLD_VERSION):
        raise CycleError("this isn't an animation of Blur (.cycle)")
    r.take(80 if version == VERSION else 56)
    _, _, last, rate, count = r.get("IIffI")
    if not (0 <= last < 100000 and rate > 0 and count <= 4096):
        raise CycleError("the file is damaged")
    r.take(count)
    if r.get("I")[0] != count:
        raise CycleError("the file is damaged")
    cycle = Cycle(rate, round(last))
    for _ in range(count):
        cycle.bones.append(Bone(r.take(r.get("I")[0]).decode("latin-1")))

    r.get("HH")
    sizes = r.get("9H")
    channels = []  # (how it is stored, its keys)
    for stored, size in enumerate(sizes):
        for identifier in r.get(f"{size}H"):
            bone, kind = divmod(identifier, 64)
            keys = []
            if bone < count and kind in (ROTATION, POSITION, SCALE):
                cycle.bones[bone].channels[kind] = keys
            channels.append((stored, keys))
    still = [one for one in channels if one[0] < VECTOR]
    moving = [one for one in channels if one[0] >= VECTOR]
    r.get("I")
    limits = [r.get("6f") if stored in (VECTOR16, VECTOR8) else None for stored, _ in moving]
    for stored, keys in still:
        keys.append((0, _value(r, stored, None)))
    if not moving:
        return cycle

    parts, _, _ = r.get("III")
    ends = [r.get("4H")[2] for _ in range(parts - 1)]
    r.take(4)

    def add(keys, frame, value):  # a block starts with the frame the one before has ended with
        if not keys or keys[-1][0] < frame:
            keys.append((frame, value))

    start = 0
    for end in ends:
        for (stored, keys), limit in zip(moving, limits):
            add(keys, start, _value(r, stored, limit))
        r.take(12)
        frames = [r.take(r.get("B")[0]) for _ in moving]
        for (stored, keys), limit, inner in zip(moving, limits, frames):
            for frame in inner:
                add(keys, start + frame, _value(r, stored, limit))
        start = end
    for (stored, keys), limit in zip(moving, limits):
        add(keys, start, _value(r, stored, limit))
    return cycle


# ---- writing ---------------------------------------------------------------------------------

def _packed(value, kind):
    if kind != ROTATION:
        return struct.pack("<3f", *value)
    length = math.sqrt(sum(x * x for x in value)) or 1.0
    value = [x / length for x in value]
    largest = max(range(4), key=lambda i: abs(value[i]))
    bits, shift = (value[largest] < 0) | largest << 1, 3
    for i in range(4):
        if i != largest:
            share = min(max(value[i] / ROOT_HALF, -1.0), 1.0) / 2 + 0.5
            bits |= round(share * 0x7FFF) << shift
            shift += 15
    return struct.pack("<3H", bits >> 32 & 0xFFFF, bits >> 16 & 0xFFFF, bits & 0xFFFF)


def _rounded(size, step):
    return (size + step - 1) // step * step


def _block(moving, first, last):
    """The values from one frame up to, but without, another one, and how much room they take in the game's memory, where
    numbers stand at multiples of 4 and blocks at multiples of 16. (In the file there are no gaps.)"""
    inner = [[(frame, value) for frame, value in keys if first < frame < last] for _, kind, keys in moving]
    head = b"".join(_packed(value_at(keys, first, kind), kind) for _, kind, keys in moving)
    vectors = sum(len(keys) for (_, kind, _), keys in zip(moving, inner) if kind != ROTATION)
    head += struct.pack("<6H", vectors, 0, 0, sum(map(len, inner)) - vectors, 0, 0)
    for keys in inner:
        head += bytes([len(keys)]) + bytes(frame - first for frame, _ in keys)
    values = b"".join(_packed(value, kind) for (_, kind, _), keys in zip(moving, inner) for _, value in keys)
    return head + values, _rounded(_rounded(len(head), 4) + len(values), 16)


def write(cycle):
    if cycle.last < 1:
        raise CycleError("an animation needs two frames at least")
    if cycle.last > 0xFFFF:
        raise CycleError("an animation can't be longer than 65,535 frames")
    still, moving = [], []
    for number, bone in enumerate(cycle.bones):
        for kind, keys in bone.channels.items():
            (moving if len(keys) > 1 else still).append((number * 64 + kind, kind, keys))
    if not moving:
        raise CycleError("nothing moves")
    for channels in (still, moving):  # vectors come before rotations, each by number
        channels.sort(key=lambda one: (one[1] == ROTATION, one[0]))
    still_vectors, moving_vectors = (sum(one[1] != ROTATION for one in channels) for channels in (still, moving))

    out = bytearray(struct.pack("<II", VERSION, 0) + NO_TRANSFORM * 2)
    out += struct.pack("<IIffI", 0, cycle.last + 1, cycle.last, cycle.rate, len(cycle.bones))
    out += bytes(len(cycle.bones)) + struct.pack("<I", len(cycle.bones))
    for bone in cycle.bones:
        name = bone.name.encode("latin-1", "replace")
        out += struct.pack("<I", len(name)) + name
    out += struct.pack("<HH9H", len(still), len(moving), still_vectors, 0, len(still) - still_vectors,
                       moving_vectors, 0, 0, len(moving) - moving_vectors, 0, 0)
    out += b"".join(struct.pack("<H", one[0]) for one in still + moving)
    values = b"".join(_packed(keys[0][1], kind) for _, kind, keys in still)
    out += struct.pack("<I", len(values)) + values

    # As many frames in a block as fit into it.
    blocks, first = [], 0
    while first < cycle.last:
        length = min(MOST_FRAMES, cycle.last - first)
        block, size = _block(moving, first, first + length)
        while size > MOST_BYTES:
            if length == 1:
                raise CycleError("too many parts move at once")
            length //= 2
            block, size = _block(moving, first, first + length)
        first += length
        blocks.append((length, size, first, block))
    end = b"".join(_packed(value_at(keys, cycle.last, kind), kind) for _, kind, keys in moving)
    end_size = _rounded(len(end) + 12 + len(moving), 16)
    out += struct.pack("<III", len(blocks) + 1, sum(size for _, size, _, _ in blocks) + end_size, 0)
    for length, size, last, _ in blocks:
        out += struct.pack("<4H", length, size, last, 0)
    out += struct.pack("<HH", 0, end_size)
    return bytes(out) + b"".join(block for _, _, _, block in blocks) + end
