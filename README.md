# CareSight AI

Real-time fall detection from an ordinary webcam. CareSight tracks a person's pose, classifies
their motion over the last 1.5 seconds, and raises an alert when it looks like a fall.

![Recorded-video analysis showing a detected fall](docs/dashboard.png)

## Features

- **Live monitoring** at 10 frames per second, with a pose overlay and an audible alert
- **Video analysis** with a timeline of fall probability
- **Incident log** where a caregiver confirms falls or marks false alarms
- **Private by design:** everything runs on your machine, and no images or video are stored

## Results

Measured on the 70 eye-level videos of the UR Fall Detection dataset (30 falls, 40 daily activities):

| Metric | Mean | Range over 5 repeats |
|---|---|---|
| Falls detected (sensitivity) | 94.0% | 93.3–96.7% |
| Other activities without a false alarm (specificity) | 92.5% | 87.5–95.0% |
| Window-level ROC AUC | 0.989 | 0.979–0.994 |

These come from nested cross-validation grouped by video. Every video is scored by a model that never
saw it, and the model type and alarm threshold are chosen without looking at the test videos.
Full details are in [`backend/models/metrics.json`](backend/models/metrics.json).

## How it works

```
webcam or video → MediaPipe Pose → 1.5 s window → 15 motion features → classifier → alarm rule → incident log
```

- **Pose instead of raw pixels.** The dataset filmed falls and daily activities in different rooms, so an
  image classifier could score well by recognising the room. Features are measured relative to the
  person's torso length and leave out their position in the frame.
- **Motion instead of posture.** Lying down is not an emergency, and pose tracking often loses a person
  lying still. The features describe how fast the head, shoulders and hips drop and how the torso rotates.
- **A simple model.** Logistic regression was preferred over a random forest in 23 of 25 cross-validation folds.
- **An alarm rule.** Two consecutive windows above the threshold raise one alarm, followed by a 10-second cooldown.
- **Shared code.** Training and live detection use the same feature and alarm code.

## Run it

You need Python 3.11 and Node 20 or newer. In two terminals:

```bash
./start_backend.sh     # http://localhost:8000
./start_frontend.sh    # http://localhost:3000
```

Open http://localhost:3000. The first start installs dependencies and downloads the pose model (9 MB).

To retrain, or to enable the sample videos in the app (about 100 MB):

```bash
cd backend
.venv/bin/python -m ml.download
.venv/bin/python -m ml.train        # about 5 minutes
```

Tests:

```bash
cd backend && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest
cd client && npm test
```

## Project layout

| Path | Contents |
|---|---|
| `backend/caresight/` | Pose tracking, features, streaming detector, API, incident store |
| `backend/ml/` | Dataset download, labelling, evaluation and training |
| `backend/tests/` | Backend tests |
| `client/src/` | React dashboard |

## Limitations

- The dataset is small and staged, with healthy adults in a few rooms. The same people appear in several
  videos, so accuracy for new people and real homes is likely to be lower.
- Lying down on purpose is the most common false alarm.
- It tracks one person and needs most of the body in view.
- The server has no login and listens only on your own machine by default. Add authentication and HTTPS
  before exposing it to a network.
- This is a research prototype, not a medical device.

## Credits

Training data: Bogdan Kwolek and Michal Kepski, *Human fall detection on embedded platform using depth maps
and wireless accelerometer*, Computer Methods and Programs in Biomedicine 117(3), 2014, 489–501.
The [dataset](https://fenix.ur.edu.pl/~mkepski/ds/uf.html) is licensed CC BY-NC-SA 4.0 for non-commercial
academic use; it is not included here, and the trained classifier is derived from it.
Pose estimation uses [MediaPipe](https://ai.google.dev/edge/mediapipe).
