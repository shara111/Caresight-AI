"""HTTP API. Create the app with create_app()."""
import json
import math
import tempfile
import threading
import time
import uuid
from pathlib import Path

import cv2
import numpy as np
from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from .config import BASE_DIR, DATASET_DIR, DB_PATH, METRICS_FILE
from .detector import FallDetector, load_model, sample_video, urfd_rgb
from .store import STATUSES, IncidentStore

MAX_UPLOAD_BYTES = 100 * 1024 * 1024
MAX_FRAME_BYTES = 2 * 1024 * 1024
MAX_VIDEO_S = 300
MAX_SESSIONS = 8
SESSION_IDLE_S = 60
CLIENT_BUILD = BASE_DIR.parent / "client" / "build"

SAMPLES = {
    "fall-01": "Fall while walking",
    "fall-20": "Fall from a chair",
    "adl-07": "Walking in and sitting down",
    "adl-31": "Getting down on the floor on purpose (known false alarm)",
}


class Session:
    def __init__(self, detector):
        self.detector = detector
        self.lock = threading.Lock()
        self.last_seen = time.monotonic()
        self.last_t = -1.0
        self.closed = False

    def close(self):
        with self.lock:
            if not self.closed:
                self.closed = True
                self.detector.close()


class Sessions:
    """Live streams, each with its own tracking state. Idle ones are dropped."""

    def __init__(self, make_detector):
        self._make = make_detector
        self._items = {}
        self._lock = threading.Lock()

    def create(self):
        with self._lock:
            now = time.monotonic()
            for key in [k for k, s in self._items.items() if now - s.last_seen > SESSION_IDLE_S]:
                self._items.pop(key).close()
            if len(self._items) >= MAX_SESSIONS:
                abort(503, "Too many live sessions")
            key = uuid.uuid4().hex
            self._items[key] = Session(self._make())
            return key

    def get(self, key):
        with self._lock:
            session = self._items.get(key)
            if session is None:
                abort(404, "Session not found or expired")
            session.last_seen = time.monotonic()
            return session

    def remove(self, key):
        with self._lock:
            session = self._items.pop(key, None)
        if session:
            session.close()


def to_json(reading):
    """Make a detector reading serialisable; drops the array if nobody was found."""
    pose = reading["pose"]
    return {**reading, "pose": None if pose is None else np.round(pose, 3).tolist()}


def create_app(db_path=DB_PATH, make_detector=None):
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    store = IncidentStore(db_path)
    if make_detector is None:
        bundle = load_model()

        def make_detector():
            return FallDetector(bundle)
    sessions = Sessions(make_detector)

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.description), error.code

    @app.get("/api/health")
    def health():
        metrics = json.loads(METRICS_FILE.read_text()) if METRICS_FILE.exists() else None
        return jsonify(status="ok", metrics=metrics)

    # --- live monitoring ---

    @app.post("/api/sessions")
    def create_session():
        return jsonify(id=sessions.create()), 201

    @app.delete("/api/sessions/<key>")
    def delete_session(key):
        sessions.remove(key)
        return "", 204

    @app.post("/api/sessions/<key>/frames")
    def push_frame(key):
        """Body: one JPEG or PNG. Query: t = capture time in seconds, increasing."""
        t = request.args.get("t", type=float)
        if t is None or not math.isfinite(t) or not 0 <= t < 1e9:
            abort(400, "Query parameter t must be a time in seconds")
        if (request.content_length or 0) > MAX_FRAME_BYTES:
            abort(413, "Frame is too large")
        data = np.frombuffer(request.get_data(), np.uint8)
        frame = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
        if frame is None:
            abort(400, "Body must be a JPEG or PNG image")
        session = sessions.get(key)
        with session.lock:
            if session.closed:
                abort(404, "Session not found or expired")
            if t <= session.last_t:
                abort(409, "Frames must arrive in time order")
            session.last_t = t
            reading = session.detector.process(frame, t)
        if reading["alarm"]:
            reading["incident_id"] = store.add("webcam", "Live monitoring", reading["probability"])
        return jsonify(to_json(reading))

    # --- recorded video ---

    def analyze(path, source, detail, crop=None):
        detector = make_detector()
        timeline, alarms = [], []
        try:
            for t, frame in sample_video(path, crop=crop):
                if t > MAX_VIDEO_S:
                    abort(413, f"Videos can be at most {MAX_VIDEO_S // 60} minutes long")
                reading = detector.process(frame, t)
                timeline.append({k: reading[k] for k in ("t", "person", "probability")})
                if reading["alarm"]:
                    alarms.append({"t": reading["t"], "probability": reading["probability"]})
        except ValueError as error:
            abort(400, str(error))
        finally:
            detector.close()
        if not timeline:
            abort(400, "The video has no readable frames")
        for alarm in alarms:
            store.add(source, f"{detail} at {alarm['t']:.1f}s", alarm["probability"])
        return jsonify(fall_detected=bool(alarms), alarms=alarms, timeline=timeline,
                       person_seen=any(p["person"] for p in timeline))

    @app.post("/api/analyze/video")
    def analyze_upload():
        upload = request.files.get("video")
        if upload is None:
            abort(400, "Attach a video file in the 'video' field")
        with tempfile.NamedTemporaryFile(suffix=".video") as tmp:  # deleted after analysis
            upload.save(tmp)
            tmp.flush()
            return analyze(tmp.name, "upload", (upload.filename or "video")[:100])

    @app.get("/api/samples")
    def list_samples():
        return jsonify([{"id": k, "title": v} for k, v in SAMPLES.items()
                        if (DATASET_DIR / f"{k}-cam0.mp4").exists()])

    @app.post("/api/samples/<name>/analyze")
    def analyze_sample(name):
        path = DATASET_DIR / f"{name}-cam0.mp4"
        if name not in SAMPLES or not path.exists():
            abort(404, "Sample not found")
        return analyze(path, "sample", SAMPLES[name], crop=urfd_rgb)

    # --- incidents ---

    @app.get("/api/incidents")
    def list_incidents():
        return jsonify(incidents=store.list(), counts=store.counts())

    @app.patch("/api/incidents/<int:incident_id>")
    def review_incident(incident_id):
        body = request.get_json()
        status = body.get("status") if isinstance(body, dict) else None
        if status not in STATUSES:
            abort(400, f"status must be one of: {', '.join(STATUSES)}")
        if not store.set_status(incident_id, status):
            abort(404, "Incident not found")
        return jsonify(id=incident_id, status=status)

    # --- built frontend, when present ---

    @app.get("/")
    @app.get("/<path:path>")
    def frontend(path="index.html"):
        if path.startswith("api/"):
            abort(404, "Not found")
        return send_from_directory(CLIENT_BUILD, path)

    return app
