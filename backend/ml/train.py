"""Evaluate with nested, video-grouped cross-validation, then train the final model.

Splitting by video matters: neighbouring frames are almost identical, so a
random frame split would test on near-copies of the training data.
The inner loop chooses the model and alarm threshold; the outer videos are only scored.
"""
import json
from collections import Counter

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from caresight.config import FALL_MODEL, METRICS_FILE, SAMPLE_FPS, WINDOW_S
from caresight.detector import AlarmPolicy
from caresight.features import FEATURE_NAMES
from ml.dataset import IGNORE, load_clips, stack

THRESHOLDS = np.round(np.arange(0.2, 0.96, 0.05), 2)
SEEDS = (0, 1, 2, 3, 4)

CANDIDATES = {
    "logistic_regression": lambda: make_pipeline(
        StandardScaler(), LogisticRegression(C=0.3, class_weight="balanced", max_iter=2000)),
    "random_forest": lambda: RandomForestClassifier(
        300, min_samples_leaf=5, class_weight="balanced_subsample", random_state=0, n_jobs=-1),
}


def score_clips(model, clips):
    """Per-step probabilities for each clip; None where the person was not tracked."""
    result = []
    for clip in clips:
        valid = [i for i, f in enumerate(clip.features) if f is not None]
        probabilities = [None] * len(clip.features)
        if valid:
            scores = model.predict_proba(np.array([clip.features[i] for i in valid]))[:, 1]
            for i, score in zip(valid, scores):
                probabilities[i] = float(score)
        result.append(probabilities)
    return result


def first_alarms(clip, probabilities, threshold):
    policy = AlarmPolicy(threshold)
    return [t for t, p in zip(clip.times, probabilities) if policy.update(t, p)]


def confusion(clips, scores, threshold):
    """Alarm-level outcome per clip. An alarm before the fall begins is a false alarm."""
    c, delays, wrong = Counter(), [], []
    for clip, probabilities in zip(clips, scores):
        alarms = first_alarms(clip, probabilities, threshold)
        if clip.is_fall:
            hits = [t for t in alarms if t >= clip.fall_start]
            early = len(hits) < len(alarms)
            c["tp" if hits else "fn"] += 1
            c["early"] += early
            if hits:
                delays.append(hits[0] - clip.impact)
            if not hits or early:
                wrong.append(clip.video)
        else:
            c["fp" if alarms else "tn"] += 1
            if alarms:
                wrong.append(clip.video)
    return c, delays, wrong


def balanced_accuracy(c):
    return (c["tp"] / (c["tp"] + c["fn"]) + c["tn"] / (c["tn"] + c["fp"])) / 2


def folds(videos, n, seed):
    videos = np.array(sorted(videos))
    split = StratifiedKFold(n, shuffle=True, random_state=seed)
    for train, test in split.split(videos, [v.startswith("fall") for v in videos]):
        yield set(videos[train]), set(videos[test])


def pick(clips, videos, name):
    return [c for c in clips if c.video in videos and (name == "train" or c.phase == 0)]


def tune(clips, videos, seed):
    """Choose model and threshold using only `videos`."""
    best = None
    for name, build in CANDIDATES.items():
        held_out, scores = [], []
        for train, test in folds(videos, 4, seed):
            model = build().fit(*stack(pick(clips, train, "train")))
            part = pick(clips, test, "test")
            held_out += part
            scores += score_clips(model, part)
        results = [balanced_accuracy(confusion(held_out, scores, th)[0]) for th in THRESHOLDS]
        top = max(results)
        # Middle of the best thresholds: less sensitive to noise than either edge.
        threshold = float(np.median([th for th, r in zip(THRESHOLDS, results) if r == top]))
        if best is None or top > best[0]:
            best = (top, name, threshold)
    return best[1], best[2]


def evaluate(clips):
    videos = {c.video for c in clips}
    runs, chosen, mistakes, all_delays = [], Counter(), Counter(), []
    for seed in SEEDS:
        total, y, p = Counter(), [], []
        for train, test in folds(videos, 5, seed):
            name, threshold = tune(clips, train, seed)
            chosen[name] += 1
            model = CANDIDATES[name]().fit(*stack(pick(clips, train, "train")))
            part = pick(clips, test, "test")
            scores = score_clips(model, part)
            c, delays, wrong = confusion(part, scores, threshold)
            total += c
            all_delays += delays
            mistakes.update(wrong)
            for clip, probabilities in zip(part, scores):
                for target, probability in zip(clip.labels, probabilities):
                    if target != IGNORE and probability is not None:
                        y.append(target)
                        p.append(probability)
        runs.append({
            "sensitivity": total["tp"] / (total["tp"] + total["fn"]),
            "specificity": total["tn"] / (total["tn"] + total["fp"]),
            "balanced_accuracy": balanced_accuracy(total),
            "early_alarms": total["early"],
            "window_roc_auc": roc_auc_score(y, p),
            "window_average_precision": average_precision_score(y, p),
            **{k: total[k] for k in ("tp", "fn", "fp", "tn")},
        })
        print("seed", seed, {k: round(float(v), 3) for k, v in runs[-1].items()}, flush=True)
    summary = {
        k: {"mean": round(float(np.mean([r[k] for r in runs])), 3),
            "min": round(float(min(r[k] for r in runs)), 3),
            "max": round(float(max(r[k] for r in runs)), 3)}
        for k in runs[0]
    }
    summary["median_delay_after_impact_s"] = round(float(np.median(all_delays)), 2)
    return summary, dict(chosen), dict(mistakes.most_common())


def main():
    clips = load_clips()
    x, y = stack(clips)
    print(f"{len(x)} windows, {int(y.sum())} positive")
    summary, chosen, mistakes = evaluate(clips)

    name, threshold = tune(clips, {c.video for c in clips}, 0)
    model = CANDIDATES[name]().fit(x, y)
    if name == "random_forest":
        model.n_jobs = 1  # thread start-up costs more than single-row prediction
    joblib.dump({"model": model, "threshold": threshold}, FALL_MODEL)
    report = {
        "dataset": "UR Fall Detection, camera 0 (30 falls, 40 daily activities)",
        "protocol": f"nested 5-fold cross-validation grouped by video, {len(SEEDS)} repeats",
        "final_model": name, "threshold": threshold,
        "sample_fps": SAMPLE_FPS, "window_s": WINDOW_S, "features": list(FEATURE_NAMES),
        "cross_validation": summary,
        "models_chosen_by_inner_loop": chosen,
        "videos_misjudged": mistakes,
    }
    METRICS_FILE.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
