"""Lanelet Annotation Tool — entry point."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Prevent OpenCV's bundled Qt plugins from clashing with PyQt5
os.environ.pop("QT_QPA_PLATFORM_PLUGIN_PATH", None)
os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = ""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QSplitter,
)

from canvas import AnnotationCanvas
from data_model import AnnotationDocument
from frame_loader import extract_frame_from_video, load_frame
from io_handler import load_annotation, save_annotation
from sidebar import Sidebar


class MainWindow(QMainWindow):
    def __init__(self, doc: AnnotationDocument, frame=None, save_dir: str = ""):
        super().__init__()
        self.doc = doc
        self.save_dir = save_dir
        self._update_title()
        self.resize(1400, 800)

        # Canvas
        self.canvas = AnnotationCanvas()
        self.canvas.lane_groups = doc.lane_groups
        if frame is not None:
            self.canvas.set_background(frame)

        # Sidebar
        self.sidebar = Sidebar(self.canvas, doc, save_dir=save_dir)

        # Menu bar
        self._build_menu_bar()

        # Layout
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self.canvas)
        splitter.addWidget(self.sidebar)
        splitter.setSizes([1000, 400])
        self.setCentralWidget(splitter)

        # If document has existing lanes, redraw
        if doc.lane_groups:
            self.canvas.redraw_all_lanes()
            self.sidebar.refresh_tree()

    def _update_title(self) -> None:
        self.setWindowTitle(f"Lanelet Annotator — {self.doc.camera or 'untitled'}")

    def _build_menu_bar(self) -> None:
        menu_bar = self.menuBar()

        # ---- File menu ----
        file_menu = menu_bar.addMenu("&File")

        open_image_act = QAction("Open &Image/Frame...", self)
        open_image_act.setShortcut(QKeySequence("Ctrl+O"))
        open_image_act.triggered.connect(self._open_image)
        file_menu.addAction(open_image_act)

        open_video_act = QAction("Open &Video...", self)
        open_video_act.triggered.connect(self._open_video)
        file_menu.addAction(open_video_act)

        file_menu.addSeparator()

        load_ann_act = QAction("&Load Annotation...", self)
        load_ann_act.setShortcut(QKeySequence("Ctrl+L"))
        load_ann_act.triggered.connect(self.sidebar._load)
        file_menu.addAction(load_ann_act)

        save_act = QAction("&Save Annotation...", self)
        save_act.setShortcut(QKeySequence("Ctrl+S"))
        save_act.triggered.connect(self.sidebar._save)
        file_menu.addAction(save_act)

        file_menu.addSeparator()

        export_act = QAction("&Export Image...", self)
        export_act.setShortcut(QKeySequence("Ctrl+E"))
        export_act.triggered.connect(self.sidebar._export_image)
        file_menu.addAction(export_act)

        file_menu.addSeparator()

        quit_act = QAction("&Quit", self)
        quit_act.setShortcut(QKeySequence("Ctrl+Q"))
        quit_act.triggered.connect(self.close)
        file_menu.addAction(quit_act)

    # ------------------------------------------------------------------
    # Open new frame sources
    # ------------------------------------------------------------------

    def _reset_document(self, camera: str, image: str, save_dir: str) -> None:
        """Clear all annotations and reset for a new location.

        If an annotation.json exists in save_dir, auto-load it.
        """
        self.doc.camera = camera
        self.doc.image = image
        self.doc.lane_groups.clear()
        self.save_dir = save_dir
        self.sidebar.save_dir = save_dir
        self.sidebar._global_lane_counter = 0
        self.canvas.lane_groups = self.doc.lane_groups
        self.canvas.active_lane = None
        self.canvas.active_group = None

        # Auto-load existing annotation from the same folder
        ann_path = Path(save_dir) / "annotation.json"
        if ann_path.is_file():
            loaded = load_annotation(ann_path)
            self.doc.lane_groups = loaded.lane_groups
            self.canvas.lane_groups = self.doc.lane_groups
            self.sidebar._global_lane_counter = sum(
                len(g.lanes) for g in self.doc.lane_groups
            )

        self.canvas.redraw_all_lanes()
        self.sidebar.refresh_tree()
        self._update_title()

    def _open_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Image / Frame",
            self.save_dir,
            "Images & Arrays (*.png *.jpg *.jpeg *.bmp *.npy);;All Files (*)",
        )
        if not path:
            return
        frame = load_frame(path)
        self._reset_document(
            camera=Path(path).resolve().parent.name,
            image=Path(path).name,
            save_dir=str(Path(path).resolve().parent),
        )
        self.canvas.set_background(frame)

    def _open_video(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Video",
            self.save_dir,
            "Video Files (*.mp4 *.avi *.mkv *.mov);;All Files (*)",
        )
        if not path:
            return
        frame = extract_frame_from_video(path, frame_index=0)
        self._reset_document(
            camera=Path(path).resolve().parent.name,
            image=Path(path).name,
            save_dir=str(Path(path).resolve().parent),
        )
        self.canvas.set_background(frame)


def main():
    parser = argparse.ArgumentParser(description="Lanelet Annotation Tool")
    parser.add_argument("--video", type=str, help="Path to video file")
    parser.add_argument("--image", type=str, help="Path to image or .npy frame")
    parser.add_argument("--frame", type=int, default=0, help="Frame index for video")
    parser.add_argument("--camera", type=str, default="", help="Camera name")
    parser.add_argument("--load", type=str, help="Load existing annotation JSON")
    args = parser.parse_args()

    # Load or create document
    if args.load:
        doc = load_annotation(args.load)
        if args.camera:
            doc.camera = args.camera
    else:
        doc = AnnotationDocument(camera=args.camera)

    # Load frame
    frame = None
    save_dir = ""
    if args.video:
        frame = extract_frame_from_video(args.video, args.frame)
        doc.image = str(Path(args.video).name)
        save_dir = str(Path(args.video).resolve().parent)
    elif args.image:
        frame = load_frame(args.image)
        doc.image = str(Path(args.image).name)
        save_dir = str(Path(args.image).resolve().parent)

    app = QApplication(sys.argv)
    window = MainWindow(doc, frame, save_dir=save_dir)
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
