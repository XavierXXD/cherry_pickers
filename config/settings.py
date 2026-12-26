from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "output"
DEFAULT_TIMEOUT_SECONDS = 30
MAX_WORKERS = 3
