#!/usr/bin/env python3
"""Reproduce the geometry used by native ThingType blitter 0x23E870."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json


@dataclass(frozen=True)
class BlitRect:
    source_x: int
    source_y: int
    destination_x: int
    destination_y: int
    width: int
    height: int

    @property
    def visible(self) -> bool:
        return self.width > 0 and self.height > 0


def calculate_native_blit_rect(
    source_width: int,
    source_height: int,
    destination_width: int,
    destination_height: int,
    offset_x: int,
    offset_y: int,
    source_origin_x: int = 0,
    source_origin_y: int = 0,
    clip_width: int = -1,
    clip_height: int = -1,
) -> BlitRect:
    """Calculate the clipped source/destination rectangle from native A/B offsets.

    Native consumer 0x28DC40 passes source origin (0, 0) and clip sentinel
    (-1, -1). A is the signed horizontal destination offset; B is vertical.
    """
    values = (
        source_width, source_height, destination_width, destination_height,
        source_origin_x, source_origin_y,
    )
    if any(not isinstance(value, int) for value in values):
        raise TypeError("dimensions and source origin must be integers")
    if any(value < 0 for value in values[:4]):
        raise ValueError("image dimensions cannot be negative")
    if not isinstance(offset_x, int) or not isinstance(offset_y, int):
        raise TypeError("A/B offsets must be integers")
    if not isinstance(clip_width, int) or not isinstance(clip_height, int):
        raise TypeError("clip dimensions must be integers")

    skip_x = max(-offset_x, 0)
    skip_y = max(-offset_y, 0)
    destination_x = max(offset_x, 0)
    destination_y = max(offset_y, 0)
    source_x = source_origin_x + skip_x
    source_y = source_origin_y + skip_y

    width = min(
        destination_width - destination_x,
        source_width - source_x,
    )
    height = min(
        destination_height - destination_y,
        source_height - source_y,
    )
    if clip_width >= 0:
        width = min(width, clip_width - skip_x)
    if clip_height >= 0:
        height = min(height, clip_height - skip_y)

    return BlitRect(
        source_x=source_x,
        source_y=source_y,
        destination_x=destination_x,
        destination_y=destination_y,
        width=max(width, 0),
        height=max(height, 0),
    )


def self_test() -> None:
    cases = [
        (
            "origin",
            (21, 19, 32, 32, 0, 0),
            BlitRect(0, 0, 0, 0, 21, 19),
        ),
        (
            "positive_offset",
            (17, 16, 32, 32, 15, 0),
            BlitRect(0, 0, 15, 0, 17, 16),
        ),
        (
            "negative_offset",
            (20, 18, 32, 32, -5, -3),
            BlitRect(5, 3, 0, 0, 15, 15),
        ),
        (
            "fully_clipped",
            (17, 17, 32, 32, 32, 32),
            BlitRect(0, 0, 32, 32, 0, 0),
        ),
        (
            "right_bottom_clip",
            (32, 13, 32, 32, 4, 16),
            BlitRect(0, 0, 4, 16, 28, 13),
        ),
        (
            "source_origin",
            (30, 30, 32, 32, -2, 3, 4, 5),
            BlitRect(6, 5, 0, 3, 26, 27),
        ),
    ]
    for name, args, expected in cases:
        actual = calculate_native_blit_rect(*args)
        if actual != expected:
            raise AssertionError(
                "{}: expected {}, got {}".format(name, expected, actual)
            )

    clipped = calculate_native_blit_rect(
        30, 30, 32, 32, -2, 3,
        source_origin_x=4, source_origin_y=5,
        clip_width=20, clip_height=24,
    )
    if clipped != BlitRect(6, 5, 0, 3, 14, 21):
        raise AssertionError("optional clip rectangle self-test failed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--source-width", type=int)
    parser.add_argument("--source-height", type=int)
    parser.add_argument("--destination-width", type=int)
    parser.add_argument("--destination-height", type=int)
    parser.add_argument("--a", type=int, help="native horizontal offset")
    parser.add_argument("--b", type=int, help="native vertical offset")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        print("native blit geometry self-test: PASS")
        return

    required = (
        args.source_width, args.source_height,
        args.destination_width, args.destination_height,
        args.a, args.b,
    )
    if any(value is None for value in required):
        parser.error("supply source/destination dimensions and both --a/--b")
    result = calculate_native_blit_rect(
        args.source_width, args.source_height,
        args.destination_width, args.destination_height,
        args.a, args.b,
    )
    print(json.dumps(asdict(result), indent=2))


if __name__ == "__main__":
    main()
