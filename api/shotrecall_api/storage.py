"""Private object storage behind one small interface.

Local disk for development; an S3/R2 implementation only needs the same four
methods. Nothing here is publicly readable: media is served through
short-lived signed URLs (see routers/media.py).
"""

from __future__ import annotations

import io
import shutil
from pathlib import Path
from typing import BinaryIO

import numpy as np

from .config import get_settings


class LocalStorage:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError("storage key escapes the storage root")
        return p

    def put_stream(self, key: str, stream: BinaryIO) -> None:
        p = self.path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".part")
        with open(tmp, "wb") as f:
            shutil.copyfileobj(stream, f)
        tmp.replace(p)

    def put_bytes(self, key: str, data: bytes) -> None:
        self.put_stream(key, io.BytesIO(data))

    def exists(self, key: str) -> bool:
        return self.path(key).exists()

    def delete(self, key: str | None) -> None:
        if key:
            self.path(key).unlink(missing_ok=True)


def get_storage() -> LocalStorage:
    return LocalStorage(get_settings().storage_dir)


def save_pose(storage: LocalStorage, key: str, track: np.ndarray, fps: float, aspect: float) -> None:
    buf = io.BytesIO()
    np.savez_compressed(buf, track=track.astype(np.float32), fps=fps, aspect=aspect)
    storage.put_bytes(key, buf.getvalue())


def load_pose(storage: LocalStorage, key: str) -> tuple[np.ndarray, float, float]:
    with np.load(storage.path(key)) as z:
        return z["track"], float(z["fps"]), float(z["aspect"])
