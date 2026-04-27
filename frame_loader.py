"""Frame loading utilities — extract from video or load image/numpy."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def extract_frame_from_video(video_path: str | Path, frame_index: int = 0) -> np.ndarray:
    """Extract a single frame from a video file.

    Returns BGR ndarray (H, W, 3).
    """
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise FileNotFoundError(f"Cannot open video: {video_path}")
    if frame_index > 0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
    ret, frame = cap.read()
    cap.release()
    if not ret:
        raise RuntimeError(f"Failed to read frame {frame_index} from {video_path}")
    return frame


def load_frame(path: str | Path) -> np.ndarray:
    """Load a frame from an image file (.jpg/.png) or numpy file (.npy).

    Returns BGR ndarray (H, W, 3).
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Frame not found: {path}")

    if path.suffix == ".npy":
        arr = np.load(str(path))
        # If already 3-channel, assume BGR from OpenCV pipeline
        if arr.ndim == 2:
            arr = cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR)
        return arr
    else:
        frame = cv2.imread(str(path))
        if frame is None:
            raise RuntimeError(f"Failed to load image: {path}")
        return frame
