import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = Path(os.environ.get("OUTPUT_DIR", str(BASE_DIR / "output")))
# Per-request upstream timeout. Kept low because the orchestrator issues many
# sequential/parallel requests and Cloud Run caps the whole request at 300s.
HTTP_TIMEOUT_SECONDS = int(os.environ.get("HTTP_TIMEOUT_SECONDS", "10"))
# How long chart data is reused across concurrent agents/requests.
CHART_CACHE_TTL = float(os.environ.get("CHART_CACHE_TTL", "60"))
# User-Agent sent to Yahoo. SEC has its own (see utils/data_fetcher).
SCRAPER_USER_AGENT = os.environ.get(
    "SCRAPER_USER_AGENT",
    "StockSwarmResearch/1.0 (+https://github.com/XavierXXD/cherry_pickers)",
)
MAX_WORKERS = int(os.environ.get("MAX_WORKERS", "3"))
MAX_CANDIDATE_WORKERS = int(os.environ.get("MAX_CANDIDATE_WORKERS", "3"))