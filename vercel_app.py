"""Vercel entry point for the ShotRecall API (the web app is a separate Vercel project in web/).

Serverless mode (see shotrecall_api.config): Postgres for data and pose files,
no background worker, and no real-video indexing (MediaPipe is too large for a
function). Everything else, including the synthetic demo, runs as normal.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "ml"), str(ROOT / "api")]

from shotrecall_api.main import app  # noqa: E402,F401
