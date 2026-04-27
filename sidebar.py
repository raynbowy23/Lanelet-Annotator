"""Sidebar — lane group tree, relationship controls, save/load actions."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from canvas import AnnotationCanvas, CanvasMode
from colors import get_lane_color
from data_model import AnnotationDocument, Lane, LaneGroup, Relationship
from io_handler import load_annotation, save_annotation


class Sidebar(QWidget):
    """Sidebar with lane groups tree, relationship controls, and file actions."""

    active_lane_changed = pyqtSignal(object, object)  # (LaneGroup, Lane)
    mode_changed = pyqtSignal(object)  # CanvasMode

    def __init__(self, canvas: AnnotationCanvas, doc: AnnotationDocument, save_dir: str = "", parent=None):
        super().__init__(parent)
        self.canvas = canvas
        self.doc = doc
        self.save_dir = save_dir  # default save directory (same as frame source)
        self._global_lane_counter = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        # ---- Lane Groups ----
        layout.addWidget(QLabel("<b>Lane Groups</b>"))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Name", "ID"])
        self.tree.setColumnWidth(0, 200)
        self.tree.itemClicked.connect(self._on_tree_click)
        layout.addWidget(self.tree)

        btn_row = QHBoxLayout()
        btn_add_group = QPushButton("Add Group")
        btn_add_group.clicked.connect(self._add_group)
        btn_row.addWidget(btn_add_group)

        btn_add_lane = QPushButton("Add Lane")
        btn_add_lane.clicked.connect(self._add_lane)
        btn_row.addWidget(btn_add_lane)

        btn_remove = QPushButton("Remove")
        btn_remove.clicked.connect(self._remove_selected)
        btn_row.addWidget(btn_remove)
        layout.addLayout(btn_row)

        # Lane ordering / reassignment
        order_row = QHBoxLayout()
        btn_up = QPushButton("Move Up")
        btn_up.clicked.connect(self._move_lane_up)
        order_row.addWidget(btn_up)

        btn_down = QPushButton("Move Down")
        btn_down.clicked.connect(self._move_lane_down)
        order_row.addWidget(btn_down)

        btn_move_group = QPushButton("Move to Group...")
        btn_move_group.clicked.connect(self._move_lane_to_group)
        order_row.addWidget(btn_move_group)
        layout.addLayout(order_row)

        # ---- Relationships ----
        layout.addWidget(QLabel("<b>Relationships</b>"))

        mode_row = QHBoxLayout()
        self.btn_draw = QPushButton("Draw")
        self.btn_draw.setCheckable(True)
        self.btn_draw.setChecked(True)
        self.btn_draw.clicked.connect(lambda: self._set_mode(CanvasMode.DRAW))
        mode_row.addWidget(self.btn_draw)

        self.btn_edit = QPushButton("Edit")
        self.btn_edit.setCheckable(True)
        self.btn_edit.clicked.connect(lambda: self._set_mode(CanvasMode.EDIT))
        mode_row.addWidget(self.btn_edit)

        self.btn_succ = QPushButton("Successor")
        self.btn_succ.setCheckable(True)
        self.btn_succ.clicked.connect(lambda: self._set_mode(CanvasMode.SUCCESSOR))
        mode_row.addWidget(self.btn_succ)

        self.btn_adj = QPushButton("Adjacent")
        self.btn_adj.setCheckable(True)
        self.btn_adj.clicked.connect(lambda: self._set_mode(CanvasMode.ADJACENT))
        mode_row.addWidget(self.btn_adj)

        self._mode_buttons = [self.btn_draw, self.btn_edit, self.btn_succ, self.btn_adj]
        layout.addLayout(mode_row)

        self.rel_list = QListWidget()
        layout.addWidget(self.rel_list)

        btn_del_rel = QPushButton("Delete Relationship")
        btn_del_rel.clicked.connect(self._delete_relationship)
        layout.addWidget(btn_del_rel)

        # ---- Actions ----
        layout.addWidget(QLabel("<b>Actions</b>"))
        action_row = QHBoxLayout()
        btn_save = QPushButton("Save")
        btn_save.clicked.connect(self._save)
        action_row.addWidget(btn_save)

        btn_load = QPushButton("Load")
        btn_load.clicked.connect(self._load)
        action_row.addWidget(btn_load)

        btn_export = QPushButton("Export Image")
        btn_export.clicked.connect(self._export_image)
        action_row.addWidget(btn_export)
        layout.addLayout(action_row)

        # Connect canvas signals
        self.canvas.lane_clicked.connect(self._refresh_relationships)

    # ------------------------------------------------------------------
    # Mode
    # ------------------------------------------------------------------

    def _set_mode(self, mode: CanvasMode) -> None:
        for btn in self._mode_buttons:
            btn.setChecked(False)
        {
            CanvasMode.DRAW: self.btn_draw,
            CanvasMode.EDIT: self.btn_edit,
            CanvasMode.SUCCESSOR: self.btn_succ,
            CanvasMode.ADJACENT: self.btn_adj,
        }[mode].setChecked(True)

        self.canvas.set_mode(mode)
        self.mode_changed.emit(mode)

    # ------------------------------------------------------------------
    # Tree management
    # ------------------------------------------------------------------

    def refresh_tree(self) -> None:
        """Rebuild the tree from the document."""
        self.tree.clear()
        for group in self.doc.lane_groups:
            g_item = QTreeWidgetItem(
                [f"Group {group.group_id} ({len(group.lanes)} lanes)", str(group.group_id)]
            )
            g_item.setData(0, Qt.UserRole, group)
            for lane in group.lanes:
                l_item = QTreeWidgetItem(
                    [f"  Lane {lane.cls_id} ({len(lane.waypoints)} pts)", str(lane.cls_id)]
                )
                l_item.setData(0, Qt.UserRole, lane)
                g_item.addChild(l_item)
            self.tree.addTopLevelItem(g_item)
            g_item.setExpanded(True)

        self._refresh_relationships(None)

    def _on_tree_click(self, item: QTreeWidgetItem, _col: int) -> None:
        obj = item.data(0, Qt.UserRole)
        if isinstance(obj, Lane):
            parent = item.parent()
            group = parent.data(0, Qt.UserRole) if parent else None
            self.canvas.active_lane = obj
            self.canvas.active_group = group
            self.active_lane_changed.emit(group, obj)
        elif isinstance(obj, LaneGroup):
            self.canvas.active_group = obj
            self.canvas.active_lane = None

    # ------------------------------------------------------------------
    # Add / Remove
    # ------------------------------------------------------------------

    def _add_group(self) -> None:
        gid = len(self.doc.lane_groups)
        group = LaneGroup(group_id=gid)
        self.doc.lane_groups.append(group)
        self.refresh_tree()

    def _add_lane(self) -> None:
        group = self.canvas.active_group
        if not group:
            if self.doc.lane_groups:
                group = self.doc.lane_groups[-1]
            else:
                self._add_group()
                group = self.doc.lane_groups[-1]

        cls_id = len(group.lanes)
        color = get_lane_color(self._global_lane_counter)
        self._global_lane_counter += 1

        lane = Lane(cls_id=cls_id, color=color)
        group.lanes.append(lane)

        self.canvas.active_group = group
        self.canvas.active_lane = lane
        self._set_mode(CanvasMode.DRAW)
        self.refresh_tree()

    def _remove_selected(self) -> None:
        item = self.tree.currentItem()
        if not item:
            return
        obj = item.data(0, Qt.UserRole)

        if isinstance(obj, Lane):
            parent = item.parent()
            group = parent.data(0, Qt.UserRole) if parent else None
            if group and obj in group.lanes:
                group.lanes.remove(obj)
                self.canvas.remove_lane_items(obj)
                if self.canvas.active_lane is obj:
                    self.canvas.active_lane = None

        elif isinstance(obj, LaneGroup):
            if obj in self.doc.lane_groups:
                self.canvas.remove_group_items(obj)
                self.doc.lane_groups.remove(obj)
                if self.canvas.active_group is obj:
                    self.canvas.active_group = None
                    self.canvas.active_lane = None

        self.refresh_tree()

    # ------------------------------------------------------------------
    # Lane ordering / reassignment
    # ------------------------------------------------------------------

    def _get_selected_lane_and_group(self):
        """Return (group, lane, index) for the selected lane, or (None, None, -1)."""
        item = self.tree.currentItem()
        if not item:
            return None, None, -1
        obj = item.data(0, Qt.UserRole)
        if not isinstance(obj, Lane):
            return None, None, -1
        parent = item.parent()
        if not parent:
            return None, None, -1
        group = parent.data(0, Qt.UserRole)
        idx = group.lanes.index(obj) if obj in group.lanes else -1
        return group, obj, idx

    def _renumber_lanes(self, group: LaneGroup) -> None:
        """Reassign cls_id = 0, 1, 2, ... based on current order in group."""
        for i, lane in enumerate(group.lanes):
            lane.cls_id = i

    def _move_lane_up(self) -> None:
        group, lane, idx = self._get_selected_lane_and_group()
        if not lane or idx <= 0:
            return
        group.lanes[idx], group.lanes[idx - 1] = group.lanes[idx - 1], group.lanes[idx]
        self._renumber_lanes(group)
        self.refresh_tree()
        self.canvas.redraw_relationships()

    def _move_lane_down(self) -> None:
        group, lane, idx = self._get_selected_lane_and_group()
        if not lane or idx < 0 or idx >= len(group.lanes) - 1:
            return
        group.lanes[idx], group.lanes[idx + 1] = group.lanes[idx + 1], group.lanes[idx]
        self._renumber_lanes(group)
        self.refresh_tree()
        self.canvas.redraw_relationships()

    def _move_lane_to_group(self) -> None:
        group, lane, idx = self._get_selected_lane_and_group()
        if not lane:
            QMessageBox.warning(self, "No lane selected", "Select a lane first.")
            return

        # Build list of target groups (exclude current)
        other_groups = [g for g in self.doc.lane_groups if g is not group]
        if not other_groups:
            QMessageBox.warning(
                self, "No other groups", "Create another group first."
            )
            return

        # Show a dialog to pick target group
        dialog = QDialog(self)
        dialog.setWindowTitle("Move Lane to Group")
        form = QFormLayout(dialog)

        combo = QComboBox()
        for g in other_groups:
            combo.addItem(f"Group {g.group_id} ({len(g.lanes)} lanes)", g)
        form.addRow("Target group:", combo)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)

        if dialog.exec_() != QDialog.Accepted:
            return

        target_group = combo.currentData()

        # Move lane
        group.lanes.remove(lane)
        self._renumber_lanes(group)

        lane.cls_id = len(target_group.lanes)
        target_group.lanes.append(lane)

        # Update canvas active references
        self.canvas.active_group = target_group
        self.canvas.active_lane = lane

        self.canvas.redraw_all_lanes()
        self.refresh_tree()

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------

    def _refresh_relationships(self, _lane) -> None:
        self.rel_list.clear()
        for group in self.doc.lane_groups:
            for rel in group.relationships:
                text = (
                    f"{rel.rel_type}: G{rel.from_group}:L{rel.from_cls} "
                    f"-> G{rel.to_group}:L{rel.to_cls}"
                )
                item = QListWidgetItem(text)
                item.setData(Qt.UserRole, (group, rel))
                self.rel_list.addItem(item)

    def _delete_relationship(self) -> None:
        item = self.rel_list.currentItem()
        if not item:
            return
        group, rel = item.data(Qt.UserRole)
        if rel in group.relationships:
            group.relationships.remove(rel)
        self._refresh_relationships(None)
        self.canvas.redraw_relationships()

    # ------------------------------------------------------------------
    # File actions
    # ------------------------------------------------------------------

    def _save(self) -> None:
        default_path = str(Path(self.save_dir) / "annotation.json") if self.save_dir else "annotation.json"
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Annotation", default_path, "JSON Files (*.json)"
        )
        if path:
            save_annotation(self.doc, path)
            QMessageBox.information(self, "Saved", f"Annotation saved to {path}")

    def _load(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Annotation", "", "JSON Files (*.json)"
        )
        if not path:
            return

        new_doc = load_annotation(path)
        self.doc.camera = new_doc.camera
        self.doc.image = new_doc.image
        self.doc.lane_groups = new_doc.lane_groups
        self.canvas.lane_groups = self.doc.lane_groups

        # Count lanes for color counter
        self._global_lane_counter = sum(
            len(g.lanes) for g in self.doc.lane_groups
        )

        self.canvas.redraw_all_lanes()
        self.refresh_tree()

    def _export_image(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Image", "annotation.png", "Images (*.png *.jpg)"
        )
        if not path:
            return
        # Grab the canvas viewport
        pixmap = self.canvas.grab()
        pixmap.save(path)
        QMessageBox.information(self, "Exported", f"Image saved to {path}")
