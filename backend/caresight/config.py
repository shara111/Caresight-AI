"""Settings shared by training and serving. Changing the first block requires retraining."""
import os
from pathlib import Path

SAMPLE_FPS = 10      # frames per second analysed, offline and live
WINDOW_S = 1.5       # seconds of motion the classifier sees
MIN_VALID_POSES = 5  # poses needed in a window before we make a prediction

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE_DIR / "models"
POSE_MODEL = MODEL_DIR / "pose_landmarker_full.task"
FALL_MODEL = MODEL_DIR / "fall_classifier.joblib"
METRICS_FILE = MODEL_DIR / "metrics.json"
DATASET_DIR = BASE_DIR / "data" / "urfd"
DB_PATH = Path(os.environ.get("CARESIGHT_DB", BASE_DIR / "data" / "caresight.db"))
