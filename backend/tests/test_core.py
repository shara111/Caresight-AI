import numpy as np
import pytest

from caresight.config import SAMPLE_FPS
from caresight.detector import AlarmPolicy, PoseWindow
from caresight.features import FEATURE_NAMES, window_features
from ml.dataset import IGNORE, NEGATIVE, POSITIVE, label
from ml.train import folds

TIMES = np.arange(15) / SAMPLE_FPS


def person(tilt_degrees=0.0, x=0.5, hip_y=0.6, size=1.0):
    """A stick figure rotated around its hips."""
    pose = np.zeros((33, 3), dtype=np.float32)
    joints = {0: -0.3, 11: -0.2, 12: -0.2, 23: 0.0, 24: 0.0, 25: 0.15, 26: 0.15, 27: 0.3, 28: 0.3}
    tilt = np.radians(tilt_degrees)
    for index, offset in joints.items():
        pose[index, :2] = x - np.sin(tilt) * offset * size, hip_y + np.cos(tilt) * offset * size
    return pose


def named(poses, times=TIMES):
    return dict(zip(FEATURE_NAMES, window_features(times, poses)))


def falling(**kwargs):
    return [person(90 * min(1, max(0, (i - 4) / 5)), **kwargs) for i in range(15)]


def test_standing_still_has_no_motion():
    f = named([person()] * 15)
    assert f["head_drop"] == pytest.approx(0, abs=1e-5)
    assert f["torso_angle_end"] == pytest.approx(0, abs=1e-3)


def test_fall_is_fast_and_ends_horizontal():
    f = named(falling())
    assert f["torso_angle_end"] == pytest.approx(90, abs=1)
    assert f["head_drop"] == pytest.approx(1.5, abs=0.05)  # head was 1.5 torso lengths above the hips
    assert f["head_speed"] > 2


def test_features_ignore_position_and_distance_from_camera():
    np.testing.assert_allclose(
        window_features(TIMES, falling()),
        window_features(TIMES, falling(x=1.1, hip_y=0.8, size=0.4)), rtol=1e-2, atol=1e-2)


def test_too_few_poses_gives_no_features():
    assert window_features(TIMES, [None] * 11 + [person()] * 4) is None


def test_window_stops_scoring_after_person_disappears():
    window = PoseWindow()
    for t in TIMES:
        window.push(t, person())
    assert window.features() is not None
    for i in range(3):
        window.push(TIMES[-1] + (i + 1) / SAMPLE_FPS, None)
    assert window.features() is None


def test_alarm_needs_consecutive_windows_and_respects_cooldown():
    policy = AlarmPolicy(0.5, consecutive=2, cooldown=10)
    readings = [(0, 0.9), (1, 0.1), (2, 0.9), (3, 0.9), (4, 0.9), (5, None), (14, 0.9), (15, 0.9)]
    assert [t for t, p in readings if policy.update(t, p)] == [3, 15]


def test_labels_around_a_fall():
    assert [label(t, 1.0, 2.0) for t in (0.5, 1.2, 1.9, 2.5, 3.0)] == [
        NEGATIVE, IGNORE, POSITIVE, POSITIVE, IGNORE]
    assert label(5, np.nan, np.nan) == NEGATIVE


def test_no_video_is_in_both_train_and_test():
    videos = {f"fall-{i}" for i in range(30)} | {f"adl-{i}" for i in range(40)}
    seen = []
    for train, test in folds(videos, 5, 0):
        assert not train & test
        seen += test
    assert sorted(seen) == sorted(videos)
