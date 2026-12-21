"""Build labelled motion windows from the UR Fall Detection videos."""
import csv
from collections import defaultdict
from dataclasses import dataclass

import joblib
import numpy as np

from caresight.config import BASE_DIR, DATASET_DIR
from caresight.detector import PoseWindow, sample_video, urfd_rgb
from caresight.pose import PoseEstimator

CACHE = BASE_DIR / "data" / "poses.joblib"
VIDEO_FPS = 30
# Each 30 fps video is sampled at 10 fps from three starting frames.
PHASES = (0, 1, 2)
EARLY_S = 0.2   # a window ending this long before impact already shows the fall
LATE_S = 0.7    # ...and one ending this long after still contains it

POSITIVE, NEGATIVE, IGNORE = 1, 0, -1


@dataclass
class Clip:
    """One pass over one video."""
    video: str
    phase: int
    times: list
    features: list      # vector or None per time step
    labels: np.ndarray
    fall_start: float   # seconds; NaN for daily activities
    impact: float

    @property
    def is_fall(self):
        return self.video.startswith("fall")


def fall_times():
    """{video: (descent start, impact)} from the dataset's posture labels.

    Labels: -1 = not lying, 0 = in between, 1 = lying on the ground.
    """
    rows = defaultdict(dict)
    with open(DATASET_DIR / "urfall-cam0-falls.csv") as f:
        for row in csv.reader(f):
            rows[row[0]][int(row[1])] = int(row[2])
    result = {}
    for video, labels in rows.items():
        impact = min(frame for frame, label in labels.items() if label == 1)
        start = impact
        while labels.get(start - 1) == 0:
            start -= 1
        result[video] = ((start - 1) / VIDEO_FPS, (impact - 1) / VIDEO_FPS)
    return result


def extract_poses():
    if CACHE.exists():
        return joblib.load(CACHE)
    poses = {}
    videos = sorted(DATASET_DIR.glob("*-cam0.mp4"))
    if len(videos) != 70:
        raise SystemExit(f"Expected 70 videos, found {len(videos)}. Run: python -m ml.download")
    for path in videos:
        name = path.stem.removesuffix("-cam0")
        for phase in PHASES:
            with PoseEstimator() as estimate:
                poses[name, phase] = [
                    (t, estimate(frame, t))
                    for t, frame in sample_video(path, phase / VIDEO_FPS, urfd_rgb)
                ]
        print("poses:", name, flush=True)
    joblib.dump(poses, CACHE)
    return poses


def label(t, start, impact):
    if np.isnan(impact) or t < start:
        return NEGATIVE
    if impact - EARLY_S <= t <= impact + LATE_S:
        return POSITIVE
    return IGNORE  # mid-descent, or already on the ground: neither class is clearly right


def load_clips():
    falls = fall_times()
    clips = []
    for (video, phase), sequence in extract_poses().items():
        start, impact = falls.get(video, (np.nan, np.nan))
        window, times, features = PoseWindow(), [], []
        for t, pose in sequence:
            window.push(t, pose)
            times.append(t)
            features.append(window.features())
        labels = np.array([label(t, start, impact) for t in times])
        clips.append(Clip(video, phase, times, features, labels, start, impact))
    return clips


def stack(clips):
    """Training matrix from the usable windows of the given clips."""
    x, y = [], []
    for clip in clips:
        for features, target in zip(clip.features, clip.labels):
            if features is not None and target != IGNORE:
                x.append(features)
                y.append(target)
    return np.array(x), np.array(y)
