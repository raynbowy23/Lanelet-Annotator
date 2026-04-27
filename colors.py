"""Color palette for lane visualization (RGB tuples)."""

from __future__ import annotations

SLOT_COLORS_RGB: list[tuple[int, int, int]] = [
    (255, 0, 0),
    (0, 115, 189),
    (120, 171, 48),
    (237, 176, 33),
    (125, 46, 143),
    (0, 191, 191),
    (217, 84, 25),
    (0, 128, 0),
    (191, 0, 191),
    (33, 179, 171),
    (140, 181, 0),
    (163, 20, 46),
    (204, 102, 0),
    (31, 120, 179),
    (148, 0, 212),
    (237, 43, 79),
    (51, 161, 201),
    (143, 237, 143),
    (255, 153, 0),
    (64, 64, 64),
]


def get_lane_color(index: int) -> tuple[int, int, int]:
    """Return an RGB color for the given lane index, cycling through the palette."""
    return SLOT_COLORS_RGB[index % len(SLOT_COLORS_RGB)]
