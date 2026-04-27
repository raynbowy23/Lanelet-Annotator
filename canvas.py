"""Annotation canvas — QGraphicsView/Scene for drawing lanes and relationships."""

from __future__ import annotations

import enum
import math
from typing import Optional

import cv2
import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QWheelEvent,
)
from PyQt5.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsPathItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
)

from data_model import Lane, LaneGroup, Relationship, Waypoint


class CanvasMode(enum.Enum):
    DRAW = "draw"
    EDIT = "edit"
    SUCCESSOR = "successor"
    ADJACENT = "adjacent"


class WaypointItem(QGraphicsEllipseItem):
    """Draggable waypoint circle that syncs back to the data model."""

    RADIUS = 5.0

    def __init__(self, lane: Lane, wp_index: int, canvas: AnnotationCanvas):
        d = self.RADIUS * 2
        super().__init__(-self.RADIUS, -self.RADIUS, d, d)
        self.lane = lane
        self.wp_index = wp_index
        self.canvas = canvas

        r, g, b = lane.color
        self.setBrush(QBrush(QColor(r, g, b)))
        self.setPen(QPen(Qt.white, 1))
        self.setPos(lane.waypoints[wp_index].x, lane.waypoints[wp_index].y)

        self.setFlags(
            QGraphicsItem.ItemIsMovable
            | QGraphicsItem.ItemIsSelectable
            | QGraphicsItem.ItemSendsGeometryChanges
        )
        self.setZValue(10)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange and self.scene():
            pos = value  # QPointF
            if 0 <= self.wp_index < len(self.lane.waypoints):
                self.lane.waypoints[self.wp_index].x = pos.x()
                self.lane.waypoints[self.wp_index].y = pos.y()
                self.canvas.redraw_lane(self.lane)
                self.canvas.redraw_relationships()
        return super().itemChange(change, value)


class AnnotationCanvas(QGraphicsView):
    """Main annotation view with drawing, editing, and relationship modes."""

    lane_clicked = pyqtSignal(object)  # emits Lane when a lane is clicked in rel mode

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.NoDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)

        # State
        self.mode = CanvasMode.DRAW
        self.active_lane: Optional[Lane] = None
        self.active_group: Optional[LaneGroup] = None

        # Drawing items keyed by id(lane)
        self._lane_paths: dict[int, QGraphicsPathItem] = {}
        self._lane_waypoints: dict[int, list[WaypointItem]] = {}
        self._relationship_arrows: list[QGraphicsLineItem] = []

        # Relationship selection state
        self._rel_first_lane: Optional[Lane] = None
        self._rel_first_group: Optional[LaneGroup] = None

        # All groups reference (set from main window)
        self.lane_groups: list[LaneGroup] = []

        # Background image
        self._bg_item: Optional[QGraphicsPixmapItem] = None

        # Pan state
        self._panning = False
        self._pan_start = QPointF()

    # ------------------------------------------------------------------
    # Background image
    # ------------------------------------------------------------------

    def set_background(self, bgr_frame: np.ndarray) -> None:
        """Set a BGR numpy frame as the background image."""
        rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        qimg = QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(qimg)

        if self._bg_item:
            self._scene.removeItem(self._bg_item)
        self._bg_item = QGraphicsPixmapItem(pixmap)
        self._bg_item.setZValue(-1)
        self._scene.addItem(self._bg_item)
        self._scene.setSceneRect(QRectF(0, 0, w, h))
        self.fitInView(self._scene.sceneRect(), Qt.KeepAspectRatio)

    # ------------------------------------------------------------------
    # Mode
    # ------------------------------------------------------------------

    def set_mode(self, mode: CanvasMode) -> None:
        self.mode = mode
        self._rel_first_lane = None
        self._rel_first_group = None
        if mode == CanvasMode.EDIT:
            self._enable_waypoint_dragging(True)
        else:
            self._enable_waypoint_dragging(mode == CanvasMode.DRAW)

    def _enable_waypoint_dragging(self, enable: bool) -> None:
        for wps in self._lane_waypoints.values():
            for wp in wps:
                wp.setFlag(QGraphicsItem.ItemIsMovable, enable)

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def redraw_lane(self, lane: Lane) -> None:
        """Redraw the polyline for a single lane."""
        key = id(lane)

        # Remove old path
        if key in self._lane_paths:
            self._scene.removeItem(self._lane_paths[key])
            del self._lane_paths[key]

        if len(lane.waypoints) < 2:
            return

        path = QPainterPath()
        path.moveTo(lane.waypoints[0].x, lane.waypoints[0].y)
        for wp in lane.waypoints[1:]:
            path.lineTo(wp.x, wp.y)

        r, g, b = lane.color
        pen = QPen(QColor(r, g, b), 3)
        pen.setCosmetic(True)
        item = QGraphicsPathItem(path)
        item.setPen(pen)
        item.setZValue(5)
        self._scene.addItem(item)
        self._lane_paths[key] = item

    def redraw_all_lanes(self) -> None:
        """Redraw all lanes from the data model."""
        # Clear existing
        for item in self._lane_paths.values():
            self._scene.removeItem(item)
        self._lane_paths.clear()

        for wps in self._lane_waypoints.values():
            for wp in wps:
                self._scene.removeItem(wp)
        self._lane_waypoints.clear()

        for group in self.lane_groups:
            for lane in group.lanes:
                self.redraw_lane(lane)
                self._create_waypoint_items(lane)

        self.redraw_relationships()

    def _create_waypoint_items(self, lane: Lane) -> None:
        """Create draggable waypoint items for a lane."""
        key = id(lane)
        # Remove old
        if key in self._lane_waypoints:
            for wp in self._lane_waypoints[key]:
                self._scene.removeItem(wp)

        items = []
        for i in range(len(lane.waypoints)):
            wp_item = WaypointItem(lane, i, self)
            self._scene.addItem(wp_item)
            items.append(wp_item)
        self._lane_waypoints[key] = items

    def _add_waypoint_to_active(self, x: float, y: float) -> None:
        """Add a waypoint to the active lane and update display."""
        if not self.active_lane:
            return
        self.active_lane.waypoints.append(Waypoint(x, y))
        self.redraw_lane(self.active_lane)
        self._create_waypoint_items(self.active_lane)

    def _insert_waypoint_on_segment(self, x: float, y: float) -> None:
        """Insert a waypoint on the nearest segment of the active lane."""
        if not self.active_lane or len(self.active_lane.waypoints) < 2:
            return

        best_idx = -1
        best_dist = float("inf")
        wps = self.active_lane.waypoints

        for i in range(len(wps) - 1):
            dist = self._point_to_segment_dist(
                x, y, wps[i].x, wps[i].y, wps[i + 1].x, wps[i + 1].y
            )
            if dist < best_dist:
                best_dist = dist
                best_idx = i + 1

        if best_idx >= 0 and best_dist < 50:
            self.active_lane.waypoints.insert(best_idx, Waypoint(x, y))
            self.redraw_lane(self.active_lane)
            self._create_waypoint_items(self.active_lane)

    @staticmethod
    def _point_to_segment_dist(
        px: float, py: float, ax: float, ay: float, bx: float, by: float
    ) -> float:
        dx, dy = bx - ax, by - ay
        if dx == 0 and dy == 0:
            return math.hypot(px - ax, py - ay)
        t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        proj_x, proj_y = ax + t * dx, ay + t * dy
        return math.hypot(px - proj_x, py - proj_y)

    def undo_last_point(self) -> None:
        """Remove the last waypoint from the active lane (Ctrl+Z)."""
        if not self.active_lane or not self.active_lane.waypoints:
            return
        self.active_lane.waypoints.pop()
        self.redraw_lane(self.active_lane)
        self._create_waypoint_items(self.active_lane)

    def finish_lane(self) -> None:
        """Finish drawing the current lane (right-click)."""
        if self.active_lane and len(self.active_lane.waypoints) < 2:
            # Remove lanes with < 2 points
            if self.active_group:
                if self.active_lane in self.active_group.lanes:
                    self.active_group.lanes.remove(self.active_lane)
                    self._cleanup_lane_items(self.active_lane)

    def _cleanup_lane_items(self, lane: Lane) -> None:
        key = id(lane)
        if key in self._lane_paths:
            self._scene.removeItem(self._lane_paths.pop(key))
        if key in self._lane_waypoints:
            for wp in self._lane_waypoints.pop(key):
                self._scene.removeItem(wp)

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------

    def redraw_relationships(self) -> None:
        """Redraw all relationship arrows."""
        for arrow in self._relationship_arrows:
            self._scene.removeItem(arrow)
        self._relationship_arrows.clear()

        for group in self.lane_groups:
            for rel in group.relationships:
                self._draw_relationship_arrow(rel)

    def _draw_relationship_arrow(self, rel: Relationship) -> None:
        from_lane = self._find_lane(rel.from_group, rel.from_cls)
        to_lane = self._find_lane(rel.to_group, rel.to_cls)
        if not from_lane or not to_lane:
            return

        fc = self._lane_centroid(from_lane)
        tc = self._lane_centroid(to_lane)
        if fc is None or tc is None:
            return

        pen = QPen(
            QColor(255, 255, 0) if rel.rel_type == "successor" else QColor(0, 255, 255),
            2,
            Qt.DashLine,
        )
        pen.setCosmetic(True)
        line = QGraphicsLineItem(fc.x(), fc.y(), tc.x(), tc.y())
        line.setPen(pen)
        line.setZValue(3)
        self._scene.addItem(line)
        self._relationship_arrows.append(line)

    def _find_lane(self, group_id: int, cls_id: int) -> Optional[Lane]:
        for g in self.lane_groups:
            if g.group_id == group_id:
                for lane in g.lanes:
                    if lane.cls_id == cls_id:
                        return lane
        return None

    @staticmethod
    def _lane_centroid(lane: Lane) -> Optional[QPointF]:
        if not lane.waypoints:
            return None
        cx = sum(wp.x for wp in lane.waypoints) / len(lane.waypoints)
        cy = sum(wp.y for wp in lane.waypoints) / len(lane.waypoints)
        return QPointF(cx, cy)

    def _find_lane_at(self, scene_pos: QPointF) -> tuple[Optional[LaneGroup], Optional[Lane]]:
        """Find the lane closest to scene_pos (within 20px threshold)."""
        best_lane = None
        best_group = None
        best_dist = 20.0

        for group in self.lane_groups:
            for lane in group.lanes:
                for wp in lane.waypoints:
                    d = math.hypot(wp.x - scene_pos.x(), wp.y - scene_pos.y())
                    if d < best_dist:
                        best_dist = d
                        best_lane = lane
                        best_group = group
        return best_group, best_lane

    def _handle_relationship_click(self, scene_pos: QPointF) -> None:
        group, lane = self._find_lane_at(scene_pos)
        if not lane or not group:
            return

        if self._rel_first_lane is None:
            self._rel_first_lane = lane
            self._rel_first_group = group
            return

        # Second click — create relationship
        rel_type = "successor" if self.mode == CanvasMode.SUCCESSOR else "adjacent"
        rel = Relationship(
            rel_type=rel_type,
            from_group=self._rel_first_group.group_id,
            from_cls=self._rel_first_lane.cls_id,
            to_group=group.group_id,
            to_cls=lane.cls_id,
        )
        self._rel_first_group.relationships.append(rel)

        # Adjacent is bidirectional — add reverse
        if rel_type == "adjacent":
            rev = Relationship(
                rel_type="adjacent",
                from_group=group.group_id,
                from_cls=lane.cls_id,
                to_group=self._rel_first_group.group_id,
                to_cls=self._rel_first_lane.cls_id,
            )
            group.relationships.append(rev)

        self._rel_first_lane = None
        self._rel_first_group = None
        self.redraw_relationships()
        self.lane_clicked.emit(None)  # signal sidebar to refresh

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------

    def mousePressEvent(self, event):
        scene_pos = self.mapToScene(event.pos())

        # Middle button → insert point on segment (draw/edit) or pan
        if event.button() == Qt.MiddleButton:
            if self.mode in (CanvasMode.DRAW, CanvasMode.EDIT):
                self._insert_waypoint_on_segment(scene_pos.x(), scene_pos.y())
                return
            self._panning = True
            self._pan_start = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
            return

        # Ctrl+Left-click → pan (any mode)
        if event.button() == Qt.LeftButton and event.modifiers() & Qt.ControlModifier:
            self._panning = True
            self._pan_start = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
            return

        # Right-click hold → pan in draw mode; track whether it was a drag
        if event.button() == Qt.RightButton:
            self._panning = True
            self._pan_start = event.pos()
            self._right_dragged = False
            self.setCursor(Qt.ClosedHandCursor)
            return

        if event.button() == Qt.LeftButton:
            if self.mode == CanvasMode.DRAW:
                self._add_waypoint_to_active(scene_pos.x(), scene_pos.y())
                return
            if self.mode in (CanvasMode.SUCCESSOR, CanvasMode.ADJACENT):
                self._handle_relationship_click(scene_pos)
                return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._panning:
            delta = event.pos() - self._pan_start
            if delta.manhattanLength() > 3:
                self._right_dragged = True
            self._pan_start = event.pos()
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - delta.x()
            )
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - delta.y()
            )
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if (event.button() in (Qt.MiddleButton, Qt.LeftButton, Qt.RightButton)
                and self._panning):
            self._panning = False
            self.setCursor(Qt.ArrowCursor)

            # Right-click release without drag → original action
            if event.button() == Qt.RightButton and not getattr(self, "_right_dragged", False):
                if self.mode == CanvasMode.DRAW:
                    self.finish_lane()
                elif self.mode in (CanvasMode.SUCCESSOR, CanvasMode.ADJACENT):
                    self._rel_first_lane = None
                    self._rel_first_group = None
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent):
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Z and event.modifiers() & Qt.ControlModifier:
            self.undo_last_point()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------
    # Removal helpers (called from sidebar)
    # ------------------------------------------------------------------

    def remove_lane_items(self, lane: Lane) -> None:
        self._cleanup_lane_items(lane)
        self.redraw_relationships()

    def remove_group_items(self, group: LaneGroup) -> None:
        for lane in group.lanes:
            self._cleanup_lane_items(lane)
        self.redraw_relationships()
