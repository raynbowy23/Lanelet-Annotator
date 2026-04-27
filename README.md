<h1 align="center">
Lanelet  Annotator
</h1>

Interactive PyQt5 tool for hand-annotating lane polylines (lanelets) and inter-lane relationships on top of a still frame or video frame. Output is a JSON document that can be used for lane graph pipeline.

<p align="center">
  <img src="public/lane_annotator.png" alt="Lane Graph Annotator Screenshot" width="60%" />
</p>

## Install

```bash
make sync        # uv sync — creates .venv and installs PyQt5, OpenCV, NumPy
```

## Run

```bash
make annotate                                    # empty canvas; use File menu to open a frame
uv run python main.py --image path/to/frame.png  # open a PNG/JPG/.npy frame
uv run python main.py --video path/to/clip.mp4 --frame 0
uv run python main.py --load path/to/annotation.json
```

If an `annotation.json` already exists in the same folder as the opened frame/video, it is auto-loaded.

## Concepts

- **LaneGroup** — a set of lanes sharing a heading direction. Heading is auto-computed from the first lane's first→last waypoint on save (`atan2(-dy, dx)`, image coords).
- **Lane** — a polyline of `Waypoint`s. `cls_id` restarts at 0 within each group; color cycles through the 20-entry `SLOT_COLORS_RGB` palette in `colors.py`.
- **Relationship** — directed edge between two lanes: `successor` (one-way) or `adjacent` (auto-mirrored to bidirectional on creation).

Coordinates are stored in **pixel space** of the source frame — the encoder normalizes to `[0,1]` downstream.

## UI cheatsheet

| Action | Input |
| --- | --- |
| Add waypoint to active lane | Left-click (Draw mode) |
| Insert waypoint on nearest segment | Middle-click (Draw/Edit) |
| Drag waypoint | Left-drag (Draw/Edit) |
| Undo last waypoint | `Ctrl+Z` |
| Finish current lane | Right-click (no drag) |
| Pan | Right-drag, middle-drag, or `Ctrl`+left-drag |
| Zoom | Scroll wheel |
| Pick lane endpoints for a relationship | Two left-clicks (Successor/Adjacent mode) |
| Cancel relationship pick | Right-click |

Sidebar: add/remove groups and lanes, reorder lanes (`Move Up`/`Down` re-numbers `cls_id`), reassign a lane to another group, delete relationships, save/load JSON, export the current view as PNG.

Menu shortcuts: `Ctrl+O` open frame, `Ctrl+L` load JSON, `Ctrl+S` save JSON, `Ctrl+E` export image, `Ctrl+Q` quit.

## Output format

`annotation.json`:

```json
{
  "camera": "cam_01",
  "image": "frame_00000.png",
  "lane_groups": [
    {
      "group_id": 0,
      "heading_deg": 12.34,
      "lanes": [
        {
          "cls_id": 0,
          "color": [255, 0, 0],
          "waypoints": [{"x": 120.5, "y": 880.0}, ...]
        }
      ],
      "relationships": [
        {"type": "successor", "from_group": 0, "from_cls": 0, "to_group": 1, "to_cls": 0}
      ]
    }
  ]
}
```

The loader also accepts a legacy flat `lanes`-only schema (waypoints as `{x,y}` dicts or `[x,y]` pairs) and folds it into a single group.

## Files

- `main.py` — `QMainWindow`, CLI args, menu bar
- `canvas.py` — `QGraphicsView` scene; draw/edit/successor/adjacent modes
- `sidebar.py` — group/lane tree, relationship list, file actions
- `data_model.py` — `Waypoint`, `Lane`, `LaneGroup`, `Relationship`, `AnnotationDocument`
- `io_handler.py` — JSON save/load (incl. legacy import)
- `frame_loader.py` — `.png`/`.jpg`/`.npy` and video frame extraction
- `colors.py` — RGB lane color palette
