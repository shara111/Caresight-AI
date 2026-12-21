"""Streaming fall detection: poses in, probabilities and alarms out."""
from collections import deque

import cv2
import joblib

from .config import FALL_MODEL, SAMPLE_FPS, WINDOW_S
from .features import window_features
from .pose import PoseEstimator

CONSECUTIVE = 2     # windows in a row above the threshold before raising an alarm
COOLDOWN_S = 10.0   # one physical fall should create one incident


class AlarmPolicy:
    """Turns noisy per-window probabilities into discrete alarms."""

    def __init__(self, threshold, consecutive=CONSECUTIVE, cooldown=COOLDOWN_S):
        self.threshold, self.consecutive, self.cooldown = threshold, consecutive, cooldown
        self._streak = 0
        self._last_alarm = None

    def update(self, t, probability):
        above = probability is not None and probability >= self.threshold
        self._streak = self._streak + 1 if above else 0
        if self._streak < self.consecutive:
            return False
        if self._last_alarm is not None and t - self._last_alarm < self.cooldown:
            return False
        self._last_alarm = t
        return True


class PoseWindow:
    """The last WINDOW_S seconds of poses."""

    def __init__(self):
        self._items = deque()

    def push(self, t, pose):
        self._items.append((t, pose))
        while self._items and t - self._items[0][0] > WINDOW_S:
            self._items.popleft()

    def features(self):
        # Nothing new was observed, so do not keep re-scoring old motion.
        if not self._items or all(p is None for _, p in list(self._items)[-3:]):
            return None
        return window_features(*zip(*self._items))


def load_model(path=FALL_MODEL):
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing. Run: python -m ml.train")
    return joblib.load(path)


class FallDetector:
    """Stateful detector for one camera or one video."""

    def __init__(self, bundle, pose_estimator=None):
        self._model = bundle["model"]
        self._pose = pose_estimator or PoseEstimator()
        self._window = PoseWindow()
        self._alarm = AlarmPolicy(bundle["threshold"])

    def process(self, frame_bgr, t):
        pose = self._pose(frame_bgr, t)
        self._window.push(t, pose)
        features = self._window.features()
        probability = None
        if features is not None:
            probability = float(self._model.predict_proba(features[None])[0, 1])
        return {
            "t": round(t, 3),
            "person": pose is not None,
            "probability": probability,
            "alarm": self._alarm.update(t, probability),
            "pose": pose,
        }

    def close(self):
        self._pose.close()


def sample_video(path, phase=0.0, crop=None):
    """Yield (seconds, frame) from a video at SAMPLE_FPS."""
    capture = cv2.VideoCapture(str(path))
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        if not capture.isOpened() or not 0 < fps <= 1000:
            raise ValueError("Could not read this file as a video")
        index, next_t = 0, phase
        while True:
            ok, frame = capture.read()
            if not ok:
                return
            t = index / fps
            if t >= next_t - 1e-6:
                yield t, crop(frame) if crop else frame
                next_t += 1 / SAMPLE_FPS
            index += 1
    finally:
        capture.release()


def urfd_rgb(frame):
    """UR Fall videos put depth on the left and colour on the right."""
    return frame[:, frame.shape[1] // 2:].copy()
