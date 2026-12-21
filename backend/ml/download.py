"""Download the pose model and the UR Fall Detection videos (about 100 MB)."""
import argparse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from caresight.config import DATASET_DIR, POSE_MODEL

POSE_URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
            "pose_landmarker_full/float16/1/pose_landmarker_full.task")
URFD_URL = "https://fenix.ur.edu.pl/~mkepski/ds/data/"


def fetch(url, path):
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".part")
    urllib.request.urlretrieve(url, partial)
    partial.rename(path)  # an interrupted download never looks complete
    print("downloaded", path.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pose-only", action="store_true", help="skip the training videos")
    args = parser.parse_args()

    fetch(POSE_URL, POSE_MODEL)
    if args.pose_only:
        return
    names = [f"fall-{i:02d}-cam0.mp4" for i in range(1, 31)]
    names += [f"adl-{i:02d}-cam0.mp4" for i in range(1, 41)]
    names += ["urfall-cam0-falls.csv", "urfall-cam0-adls.csv"]
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda n: fetch(URFD_URL + n, DATASET_DIR / n), names))


if __name__ == "__main__":
    main()
