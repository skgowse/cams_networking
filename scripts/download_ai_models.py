"""Download OpenCV Zoo ONNX face detection & recognition models into backend/app/ai/models."""

from pathlib import Path
import urllib.request

MODELS_DIR = Path(__file__).resolve().parent.parent / "backend" / "app" / "ai" / "models"
MODELS = {
    "face_detection_yunet_2023mar.onnx": (
        "https://github.com/opencv/opencv_zoo/raw/main/models/"
        "face_detection_yunet/face_detection_yunet_2023mar.onnx"
    ),
    "face_recognition_sface_2021dec.onnx": (
        "https://github.com/opencv/opencv_zoo/raw/main/models/"
        "face_recognition_sface/face_recognition_sface_2021dec.onnx"
    ),
}


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    for filename, url in MODELS.items():
        dest = MODELS_DIR / filename
        if dest.exists() and dest.stat().st_size > 0:
            print(f"Already present: {dest}")
            continue
        print(f"Downloading {filename}...")
        urllib.request.urlretrieve(url, dest)  # noqa: S310
        print(f"Saved {dest} ({dest.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
