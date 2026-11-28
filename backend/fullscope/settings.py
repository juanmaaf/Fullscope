"""Configuration from environment variables. Every variable has a safe default."""

import os
from pathlib import Path

# Where the SQLite file lives. In the container: the /data volume (compose.yaml).
DATA_DIR = Path(os.environ.get("FULLSCOPE_DATA_DIR", "data"))
DATABASE_URL = f"sqlite:///{DATA_DIR / 'fullscope.db'}"

# The built SPA (frontend/dist). Unset in development: Vite serves it.
STATIC_DIR = os.environ.get("FULLSCOPE_STATIC_DIR")
