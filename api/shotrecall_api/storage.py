"""Private object storage behind one small interface.

* ``LocalStorage``: files on disk (development, Docker).
* ``DatabaseStorage``: a ``blobs`` table (serverless hosts with no persistent disk).

Nothing here is publicly readable: media is served through short-lived signed
URLs (see routers/media.py).
"""

from __future__ import annotations

import io
import shutil
from pathlib import Path
from typing import BinaryIO

import numpy as np

from .config import get_settings


class LocalStorage:
    local = True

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

    def get_bytes(self, key: str) -> bytes:
        return self.path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self.path(key).exists()

    def delete(self, key: str | None) -> None:
        if key:
            self.path(key).unlink(missing_ok=True)


class DatabaseStorage:
    local = False

    def path(self, key: str) -> Path:
        raise NotImplementedError("database storage has no file paths; video indexing needs local storage")

    def put_bytes(self, key: str, data: bytes) -> None:
        from .db import SessionLocal
        from .models import Blob

        with SessionLocal() as db:
            db.merge(Blob(key=key, data=data))
            db.commit()

    def put_stream(self, key: str, stream: BinaryIO) -> None:
        self.put_bytes(key, stream.read())

    def get_bytes(self, key: str) -> bytes:
        from .db import SessionLocal
        from .models import Blob

        with SessionLocal() as db:
            blob = db.get(Blob, key)
            if blob is None:
                raise FileNotFoundError(key)
            return blob.data

    def exists(self, key: str) -> bool:
        from .db import SessionLocal
        from .models import Blob

        with SessionLocal() as db:
            return db.get(Blob, key) is not None

    def delete(self, key: str | None) -> None:
        if not key:
            return
        from .db import SessionLocal
        from .models import Blob

        with SessionLocal() as db:
            blob = db.get(Blob, key)
            if blob is not None:
                db.delete(blob)
                db.commit()


BLOB_PREFIX = "blob/"


def is_blob_key(key: str | None) -> bool:
    """Videos uploaded straight from the browser to Vercel Blob (browser upload mode)."""
    return bool(key) and key.startswith(BLOB_PREFIX)


def delete_blob(key: str) -> None:
    """Ask the web app, which holds the Blob credentials, to delete a video. Best effort."""
    import json
    import logging
    import urllib.request

    from .security import sign

    pathname = key[len(BLOB_PREFIX):]
    exp, sig = sign(f"/blob/delete/{pathname}", 300, "delete")
    req = urllib.request.Request(
        get_settings().web_origins[0] + "/blob/delete", method="POST",
        data=json.dumps({"pathname": pathname, "exp": exp, "sig": sig}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(req, timeout=10).close()  # noqa: S310 - our own web origin
    except OSError as e:
        logging.getLogger(__name__).warning("could not delete %s from Blob: %s", key, e)


def delete_file(storage, key: str | None) -> None:
    if is_blob_key(key):
        delete_blob(key)
    else:
        storage.delete(key)


def get_storage() -> LocalStorage | DatabaseStorage:
    s = get_settings()
    if s.storage_backend == "database":
        return DatabaseStorage()
    return LocalStorage(s.storage_dir)


def save_pose(storage, key: str, track: np.ndarray, fps: float, aspect: float) -> None:
    buf = io.BytesIO()
    np.savez_compressed(buf, track=track.astype(np.float32), fps=fps, aspect=aspect)
    storage.put_bytes(key, buf.getvalue())


def load_pose(storage, key: str) -> tuple[np.ndarray, float, float]:
    with np.load(io.BytesIO(storage.get_bytes(key))) as z:
        return z["track"], float(z["fps"]), float(z["aspect"])
