"""Turn a short window of poses into motion features.

Everything is measured relative to the person's own torso length. Absolute
image position is deliberately left out: in the training data, falls and daily
activities were filmed in different rooms, so position could leak the label.
"""
import numpy as np

from .config import MIN_VALID_POSES

NOSE, SHOULDERS, HIPS, ANKLES = 0, (11, 12), (23, 24), (27, 28)
BODY = (0, 11, 12, 23, 24, 25, 26, 27, 28)

FEATURE_NAMES = (
    "head_drop", "shoulder_drop", "hip_drop",
    "head_speed", "shoulder_speed", "hip_speed",
    "torso_angle_end", "torso_angle_max", "torso_angle_change", "torso_angle_speed",
    "body_ratio_end", "body_ratio_change",
    "height_end", "height_loss",
    "head_above_ankles_end",
)


def _max_drop(y):
    """Largest downward move from any earlier point (image y grows downward)."""
    return float(np.max(y - np.minimum.accumulate(y)))


def _peak_rate(values, t, span=0.25):
    """Fastest increase per second, measured over about `span` seconds to resist jitter."""
    best = 0.0
    for i in range(len(t)):
        j = int(np.searchsorted(t, t[i] + span - 1e-6))
        if j < len(t) and t[j] - t[i] <= 3 * span:
            best = max(best, float((values[j] - values[i]) / (t[j] - t[i])))
    return best


def window_features(times, poses):
    """Feature vector for one window, or None if the person was not tracked well enough."""
    valid = [(t, p) for t, p in zip(times, poses) if p is not None]
    if len(valid) < MIN_VALID_POSES:
        return None
    t = np.array([v[0] for v in valid], dtype=float)
    p = np.stack([v[1] for v in valid])[:, :, :2]

    head = p[:, NOSE]
    shoulders = p[:, SHOULDERS].mean(axis=1)
    hips = p[:, HIPS].mean(axis=1)
    ankles = p[:, ANKLES].mean(axis=1)

    torso = shoulders - hips
    # Foreshortening only shrinks the torso, so a high percentile is the best size estimate.
    scale = float(np.percentile(np.linalg.norm(torso, axis=1), 80))
    if scale < 0.02:
        return None

    # 0 degrees = upright, 90 = horizontal, 180 = upside down.
    angle = np.degrees(np.arctan2(np.abs(torso[:, 0]), -torso[:, 1]))
    body = p[:, BODY]
    extent = body.max(axis=1) - body.min(axis=1)
    ratio = np.clip(extent[:, 0] / np.maximum(extent[:, 1], 0.1 * scale), 0, 5)
    height = extent[:, 1] / scale

    def end(x):
        return float(np.median(x[-3:]))

    head_y, shoulder_y, hip_y = head[:, 1] / scale, shoulders[:, 1] / scale, hips[:, 1] / scale
    return np.array([
        _max_drop(head_y), _max_drop(shoulder_y), _max_drop(hip_y),
        _peak_rate(head_y, t), _peak_rate(shoulder_y, t), _peak_rate(hip_y, t),
        end(angle), float(angle.max()), end(angle) - float(np.median(angle[:3])), _peak_rate(angle, t),
        end(ratio), end(ratio) - float(np.median(ratio[:3])),
        end(height), float(height.max()) - end(height),
        end((ankles[:, 1] - head[:, 1]) / scale),
    ], dtype=np.float32)
