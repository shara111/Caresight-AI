"""Thin wrapper around MediaPipe Pose: BGR frame in, (33, 3) landmark array out."""
import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

from .config import POSE_MODEL


class PoseEstimator:
    """Tracks one person through a sequence. Create one instance per video or stream."""

    def __init__(self):
        if not POSE_MODEL.exists():
            raise FileNotFoundError(f"{POSE_MODEL} is missing. Run: python -m ml.download --pose-only")
        self._landmarker = vision.PoseLandmarker.create_from_options(
            vision.PoseLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(POSE_MODEL)),
                running_mode=vision.RunningMode.VIDEO,
                min_pose_detection_confidence=0.4,
            )
        )
        self._last_ms = -1

    def __call__(self, frame_bgr, t):
        """Return landmarks as (x, y, visibility), or None if nobody is found.

        x and y are both in units of image height, so angles and distances
        do not depend on the camera's aspect ratio.
        """
        # MediaPipe requires strictly increasing timestamps.
        self._last_ms = max(int(t * 1000), self._last_ms + 1)
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(image, self._last_ms)
        if not result.pose_landmarks:
            return None
        aspect = frame_bgr.shape[1] / frame_bgr.shape[0]
        return np.array(
            [(p.x * aspect, p.y, p.visibility) for p in result.pose_landmarks[0]], dtype=np.float32
        )

    def close(self):
        self._landmarker.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
