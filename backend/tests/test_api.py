import io

import cv2
import numpy as np
import pytest

from caresight.api import create_app


class FakeDetector:
    """Raises an alarm on the third frame."""

    def __init__(self):
        self.count = 0

    def process(self, frame, t):
        self.count += 1
        return {"t": t, "person": True, "probability": 0.95, "alarm": self.count == 3,
                "pose": np.zeros((33, 3), dtype=np.float32)}

    def close(self):
        pass


@pytest.fixture
def client(tmp_path):
    return create_app(tmp_path / "test.db", FakeDetector).test_client()


@pytest.fixture
def jpeg():
    return cv2.imencode(".jpg", np.zeros((48, 64, 3), np.uint8))[1].tobytes()


def start(client):
    return client.post("/api/sessions").get_json()["id"]


def test_live_alarm_creates_incident_that_can_be_reviewed(client, jpeg):
    url = f"/api/sessions/{start(client)}/frames"
    replies = [client.post(f"{url}?t={i / 10}", data=jpeg).get_json() for i in range(5)]
    assert [r["alarm"] for r in replies] == [False, False, True, False, False]
    incident = client.get("/api/incidents").get_json()["incidents"][0]
    assert incident["id"] == replies[2]["incident_id"]
    assert client.patch(f"/api/incidents/{incident['id']}", json={"status": "confirmed"}).status_code == 200
    assert client.get("/api/incidents").get_json()["counts"] == {"new": 0, "confirmed": 1, "false_alarm": 0}


def test_bad_frames_are_rejected(client, jpeg):
    url = f"/api/sessions/{start(client)}/frames"
    assert client.post(url, data=jpeg).status_code == 400
    assert client.post(f"{url}?t=nan", data=jpeg).status_code == 400
    assert client.post(f"{url}?t=1", data=b"not an image").status_code == 400
    assert client.post(f"{url}?t=1", data=b"").status_code == 400
    assert client.post(f"{url}?t=1", data=jpeg).status_code == 200
    assert client.post(f"{url}?t=1", data=jpeg).status_code == 409


def test_ended_session_is_gone(client, jpeg):
    key = start(client)
    assert client.delete(f"/api/sessions/{key}").status_code == 204
    assert client.post(f"/api/sessions/{key}/frames?t=0", data=jpeg).status_code == 404


def test_session_limit(client):
    codes = [client.post("/api/sessions").status_code for _ in range(9)]
    assert codes == [201] * 8 + [503]


def test_video_upload(client, tmp_path):
    path = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 30, (64, 48))
    for _ in range(30):
        writer.write(np.zeros((48, 64, 3), np.uint8))
    writer.release()
    result = client.post("/api/analyze/video", data={"video": (io.BytesIO(path.read_bytes()), "clip.avi")})
    body = result.get_json()
    assert result.status_code == 200
    assert len(body["timeline"]) == 10
    assert body["fall_detected"] and len(body["alarms"]) == 1


def test_invalid_uploads(client):
    assert client.post("/api/analyze/video").status_code == 400
    bad = {"video": (io.BytesIO(b"nope"), "x.mp4")}
    assert client.post("/api/analyze/video", data=bad).status_code == 400


def test_invalid_review(client):
    assert client.patch("/api/incidents/1", json={"status": "confirmed"}).status_code == 404
    assert client.patch("/api/incidents/1", json={"status": "bogus"}).status_code == 400
    assert client.patch("/api/incidents/1", json=["x"]).status_code == 400
    assert client.get("/api/unknown").status_code == 404
