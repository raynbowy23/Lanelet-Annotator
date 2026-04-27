"""JSON serialization / deserialization for annotation documents."""

from __future__ import annotations

import json
from pathlib import Path

from colors import get_lane_color
from data_model import (
    AnnotationDocument,
    Lane,
    LaneGroup,
    Relationship,
    Waypoint,
)


def save_annotation(doc: AnnotationDocument, path: str | Path) -> None:
    """Save an AnnotationDocument to JSON, auto-computing headings first."""
    for group in doc.lane_groups:
        group.auto_heading()

    data = {
        "camera": doc.camera,
        "image": doc.image,
        "lane_groups": [
            {
                "group_id": g.group_id,
                "heading_deg": round(g.heading_deg, 2),
                "lanes": [
                    {
                        "cls_id": lane.cls_id,
                        "color": list(lane.color),
                        "waypoints": [
                            {"x": round(wp.x, 1), "y": round(wp.y, 1)}
                            for wp in lane.waypoints
                        ],
                    }
                    for lane in g.lanes
                ],
                "relationships": [
                    {
                        "type": rel.rel_type,
                        "from_group": rel.from_group,
                        "from_cls": rel.from_cls,
                        "to_group": rel.to_group,
                        "to_cls": rel.to_cls,
                    }
                    for rel in g.relationships
                ],
            }
            for g in doc.lane_groups
        ],
    }

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def load_annotation(path: str | Path) -> AnnotationDocument:
    """Load an AnnotationDocument from JSON."""
    with open(path) as f:
        data = json.load(f)

    # Detect legacy format (flat "lanes" array without "lane_groups")
    if "lanes" in data and "lane_groups" not in data:
        return _load_legacy(data)

    doc = AnnotationDocument(
        camera=data.get("camera", ""),
        image=data.get("image", ""),
    )

    for gdata in data.get("lane_groups", []):
        group = LaneGroup(
            group_id=gdata["group_id"],
            heading_deg=gdata.get("heading_deg", 0.0),
        )
        for ldata in gdata.get("lanes", []):
            lane = Lane(
                cls_id=ldata["cls_id"],
                color=tuple(ldata["color"]),
                waypoints=[
                    Waypoint(x=wp["x"], y=wp["y"])
                    for wp in ldata.get("waypoints", [])
                ],
            )
            group.lanes.append(lane)

        for rdata in gdata.get("relationships", []):
            rel = Relationship(
                rel_type=rdata["type"],
                from_group=rdata["from_group"],
                from_cls=rdata["from_cls"],
                to_group=rdata["to_group"],
                to_cls=rdata["to_cls"],
            )
            group.relationships.append(rel)

        doc.lane_groups.append(group)

    return doc


def _load_legacy(data: dict) -> AnnotationDocument:
    """Import from legacy lanelet_result.json (flat lanes array with [[x,y]] waypoints).

    Creates a single group containing all lanes.
    """
    doc = AnnotationDocument(
        camera=data.get("camera", ""),
        image=data.get("image", ""),
    )

    group = LaneGroup(group_id=0)

    for i, ldata in enumerate(data.get("lanes", [])):
        color = get_lane_color(i)
        waypoints = []
        for wp in ldata.get("waypoints", []):
            if isinstance(wp, dict):
                waypoints.append(Waypoint(x=wp["x"], y=wp["y"]))
            elif isinstance(wp, (list, tuple)) and len(wp) >= 2:
                waypoints.append(Waypoint(x=float(wp[0]), y=float(wp[1])))

        lane = Lane(cls_id=i, color=color, waypoints=waypoints)
        group.lanes.append(lane)

    group.auto_heading()
    doc.lane_groups.append(group)
    return doc
