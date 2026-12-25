import sys
import time
from pathlib import Path

HEARTBEAT_FILE = Path("/tmp/worker-heartbeat")
MAX_AGE_SECONDS = 120


def beat() -> None:
    HEARTBEAT_FILE.touch()


def is_healthy(path: Path = HEARTBEAT_FILE, max_age: float = MAX_AGE_SECONDS) -> bool:
    try:
        return time.time() - path.stat().st_mtime < max_age
    except FileNotFoundError:
        return False


if __name__ == "__main__":
    sys.exit(0 if is_healthy() else 1)
