"""Reads every animation of the game and writes it again: the poses at every frame must be the same.

    python tools/check_cycles.py [folder with .cycle files]

Without a folder it does so with one that it makes up, long and with many parts, so that it takes several blocks.
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from blur import cycle  # noqa: E402


def difference(kind, a, b):
    if kind != cycle.ROTATION:
        return max(abs(x - y) for x, y in zip(a, b))
    return 2 * math.degrees(math.acos(min(abs(sum(x * y for x, y in zip(a, b))), 1.0)))


def made_up(parts=40, last=700):
    clip = cycle.Cycle(30.0, last)
    for number in range(parts):
        def turn(frame, speed=0.01 + number / 500):
            half = frame * speed / 2
            return (0.6 * math.sin(half), 0.0, 0.8 * math.sin(half), math.cos(half))

        bone = cycle.Bone(f"e_part_{number}")
        bone.channels[cycle.ROTATION] = [(frame, turn(frame)) for frame in range(last + 1)]
        bone.channels[cycle.POSITION] = [(0, (number * 1.0, 0.5, -2.0))]
        if number % 3 == 0:
            bone.channels[cycle.POSITION] += [(last // 2, (0.0, 1.0, 0.0)), (last, (3.0, 0.5, number * 0.25))]
        bone.channels[cycle.SCALE] = [(0, (1.0, 1.0, 1.0))]
        clip.bones.append(bone)
    return clip


def try_made_up():
    clip = made_up()
    data = cycle.write(clip)
    again = cycle.read(data)
    assert cycle.write(again) == data, "written again it has other bytes"
    assert (again.rate, again.last, [bone.name for bone in again.bones]) == (clip.rate, clip.last, [bone.name for bone in clip.bones])
    for before, after in zip(clip.bones, again.bones):
        assert set(before.channels) == set(after.channels)
        for kind, keys in before.channels.items():
            for frame in range(clip.last + 1):
                off = difference(kind, cycle.value_at(keys, frame, kind), cycle.value_at(after.channels[kind], frame, kind))
                assert off < (0.05 if kind == cycle.ROTATION else 1e-4), (before.name, kind, frame, off)
    for cut in range(0, len(data) - 1, 997):
        try:
            cycle.read(data[:cut])
        except (cycle.CycleError, ValueError):
            continue
        raise AssertionError(f"cut off after {cut} bytes, and nobody noticed")
    print(f"an animation of {len(clip.bones)} parts and {clip.last + 1} frames, {len(data):,} bytes: the same movement")
    return 0


def main():
    if len(sys.argv) < 2:
        return try_made_up()
    files = [os.path.join(folder, name) for folder, _, names in os.walk(sys.argv[1]) for name in names if name.lower().endswith(".cycle")]
    written = still = failed = 0
    worst = {cycle.ROTATION: 0.0, cycle.POSITION: 0.0, cycle.SCALE: 0.0}
    for path in files:
        with open(path, "rb") as fh:
            data = fh.read()
        try:
            clip = cycle.read(data)
            clip.bones = [bone for bone in clip.bones if bone.channels]
            if clip.last < 1 or not any(bone.moves for bone in clip.bones):
                still += 1
                continue
            again = cycle.read(cycle.write(clip))
        except cycle.CycleError as e:
            print(f"FAIL {path}: {e}")
            failed += 1
            continue
        assert (again.rate, again.last, [bone.name for bone in again.bones]) == (clip.rate, clip.last, [bone.name for bone in clip.bones])
        for before, after in zip(clip.bones, again.bones):
            for kind, keys in before.channels.items():
                for frame in range(clip.last + 1):
                    one, two = (cycle.value_at(k, frame, kind) for k in (keys, after.channels[kind]))
                    worst[kind] = max(worst[kind], difference(kind, one, two))
        written += 1
    print(f"{len(files)} files: {written} written again, {still} in which nothing moves, {failed} failed")
    print(f"largest differences: {worst[cycle.ROTATION]:.4f} degrees, {worst[cycle.POSITION]:.6f} m, scale {worst[cycle.SCALE]:.6f}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
