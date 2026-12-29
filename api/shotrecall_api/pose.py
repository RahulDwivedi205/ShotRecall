"""Video -> pose track with MediaPipe Pose Landmarker (optional dependency)."""

from __future__ import annotations

import shutil
import subprocess
import urllib.request
from pathlib import Path

import numpy as np
from shotrecall_ml.skeleton import MEDIAPIPE_INDEX

MODEL_NAME = "pose_landmarker_lite"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    f"{MODEL_NAME}/float16/latest/{MODEL_NAME}.task"
)


def model_version() -> str:
    try:
        import mediapipe

        return f"mediapipe-{mediapipe.__version__}/{MODEL_NAME}"
    except ImportError:
        return "mediapipe-missing"


def ensure_model(cache_dir: Path) -> Path:
    path = Path(cache_dir) / f"{MODEL_NAME}.task"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(MODEL_URL, tmp)  # noqa: S310 - fixed https URL
        tmp.replace(path)
    return path


def transcode(src: Path, dst: Path) -> bool:
    """H.264, at most 720p, constant 30 fps, no audio. False if FFmpeg is not installed."""
    if shutil.which("ffmpeg") is None:
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
         "-vf", "scale=-2:'min(720,ih)',fps=30", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "26", "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", str(dst)],
        check=True, timeout=600,
    )
    return True


SAMPLE_FPS = 30.0  # the browser path samples at the same rate (web/src/lib/extractPose.ts)


def extract(video: Path, model_path: Path) -> tuple[np.ndarray, float, float, dict]:
    """Return (track (T, 13, 3), fps, aspect, freeze). x and y are divided by frame height.

    Frames are placed by their real timestamps and resampled to an even 30 fps. Phone
    and WhatsApp videos often have variable frame rates and dropped frames: the first
    real clips froze for up to 0.6 s while claiming a steady 30 fps. `freeze` reports
    the longest and total frozen time in seconds.
    """
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python.core.base_options import BaseOptions
    from mediapipe.tasks.python.vision import pose_landmarker as pl
    from mediapipe.tasks.python.vision.core.vision_task_running_mode import VisionTaskRunningMode

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError("could not open the video file")
    nominal = cap.get(cv2.CAP_PROP_FPS) or SAMPLE_FPS
    w = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    h = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    aspect = float(w / h) if h else 16 / 9

    options = pl.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(model_path)),
        running_mode=VisionTaskRunningMode.VIDEO,
        num_poses=1,
    )
    rows, stamps = [], []
    with pl.PoseLandmarker.create_from_options(options) as landmarker:
        i, last = 0, -1
        while True:
            ok, bgr = cap.read()
            if not ok:
                break
            ts = cap.get(cv2.CAP_PROP_POS_MSEC)
            if not stamps or ts <= stamps[-1]:  # some backends report nothing useful
                ts = stamps[-1] + 1000 / nominal if stamps else 0.0
            ms = max(last + 1, int(round(ts)))
            last = ms
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            result = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ms)
            row = np.zeros((len(MEDIAPIPE_INDEX), 3), np.float32)
            if result.pose_landmarks:
                lms = result.pose_landmarks[0]
                for k, idx in enumerate(MEDIAPIPE_INDEX):
                    lm = lms[idx]
                    row[k] = (lm.x * aspect, lm.y, lm.visibility if lm.visibility is not None else 1.0)
            rows.append(row)
            stamps.append(ts)
            i += 1
    cap.release()
    if not rows:
        raise ValueError("the video has no readable frames")
    track, freeze = resample_by_time(np.stack(rows), np.asarray(stamps) / 1000.0)
    return track, SAMPLE_FPS, aspect, freeze


def resample_by_time(rows: np.ndarray, seconds: np.ndarray) -> tuple[np.ndarray, dict]:
    """Show, at each 1/30 s, the frame on screen at that moment (as the browser does by seeking)."""
    gaps = np.diff(seconds)
    step = float(np.median(gaps)) if len(gaps) else 1 / SAMPLE_FPS
    duration = float(seconds[-1]) + step
    n = max(1, int(np.floor(duration * SAMPLE_FPS + 1e-6)))
    t = np.arange(n) / SAMPLE_FPS
    idx = np.clip(np.searchsorted(seconds, t + 1e-6, side="right") - 1, 0, len(rows) - 1)
    frozen = gaps[gaps > 2.5 * step] - step if len(gaps) else np.array([])
    return rows[idx], {"longest": round(float(frozen.max()) if len(frozen) else 0.0, 2),
                       "total": round(float(frozen.sum()), 2)}
