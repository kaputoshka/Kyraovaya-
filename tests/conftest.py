from __future__ import annotations

import os
import sys
from pathlib import Path

# Point DATABASE_URL to an in-memory SQLite DB so importing app.py does not
# require a running PostgreSQL instance.
os.environ.setdefault("DATABASE_URL", "sqlite:///")

# Make the server package importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
