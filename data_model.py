"""Data model for lanelet annotations — pure dataclasses, no external deps."""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class Waypoint:
    """A single point in pixel coordinates."""

    x: float
    y: float


@dataclass
class Lane:
    """A polyline lane within a group."""

    cls_id: int  # restarts at 0 per group
    color: tuple[int, int, int]  # RGB
    waypoints: list[Waypoint] = field(default_factory=list)


@dataclass
class Relationship:
    """Directed relationship between two lanes."""

    rel_type: str  # "successor" or "adjacent"
    from_group: int
    from_cls: int
    to_group: int
    to_cls: int


@dataclass
class LaneGroup:
    """A group of lanes sharing a heading direction."""

    group_id: int
    heading_deg: float = 0.0
    lanes: list[Lane] = field(default_factory=list)
    relationships: list[Relationship] = field(default_factory=list)

    def auto_heading(self) -> float:
        """Compute heading from the first lane's first→last waypoint.

        Uses atan2(-dy, dx) for image coords (y-down) so that
        rightward = 0 deg, upward = 90 deg.  Returns degrees.
        """
        if not self.lanes or len(self.lanes[0].waypoints) < 2:
            return self.heading_deg
        first = self.lanes[0].waypoints[0]
        last = self.lanes[0].waypoints[-1]
        dx = last.x - first.x
        dy = last.y - first.y
        heading = math.degrees(math.atan2(-dy, dx))
        self.heading_deg = heading
        return heading


@dataclass
class AnnotationDocument:
    """Top-level annotation container."""

    camera: str = ""
    image: str = ""
    lane_groups: list[LaneGroup] = field(default_factory=list)
