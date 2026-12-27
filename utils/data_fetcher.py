import json
import threading
import time
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
import os
from typing import Any, Dict, List, Tuple

from config.settings import CHART_CACHE_TTL, HTTP_TIMEOUT_SECONDS, SCRAPER_USER_AGENT

REPO_URL = "https://github.com/XavierXXD/cherry_pickers"
# SEC requires a real, identifiable contact in the User-Agent. A placeholder
# (example.com) gets requests blocked, so we never send one by default.
SEC_USER_AGENT_FALLBACK = (
    f"StockSwarmResearch/1.0 (+{REPO_URL}; contact: set SEC_USER_AGENT)"
)

_yahoo_ua = SCRAPER_USER_AGENT


def _sec_user_agent() -> str:
    """User-Agent for sec.gov, taken from SEC_USER_AGENT.

    Falls back to a repository-identified agent with an explicit placeholder for
    the contact instead of an example.com address.
    """
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if ua and "example.com" not in ua:
        return ua
    return SEC_USER_AGENT_FALLBACK


class _TTLCache:
    """Minimal thread-safe TTL cache. Only successful lookups are stored."""

    def __init__(self, ttl: float, maxsize: int = 256) -> None:
        self._ttl = ttl
        self._maxsize = maxsize
        self._data: Dict[str, Tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Tuple[bool, Any]:
        if self._ttl <= 0:
            return False, None
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return False, None
            expires_at, value = entry
            if time.monotonic() >= expires_at:
                del self._data[key]
                return False, None
            return True, value

    def set(self, key: str, value: Any) -> None:
        if self._ttl <= 0:
            return
        with self._lock:
            if len(self._data) >= self._maxsize and key not in self._data:
                self._data.pop(next(iter(self._data)))
            self._data[key] = (time.monotonic() + self._ttl, value)


# Chart data changes intradaily but not per-request; 60s keeps a swarm of
# concurrent callers from hammering the same endpoint.
_chart_cache = _TTLCache(CHART_CACHE_TTL)


def _get(url: str, timeout: int = HTTP_TIMEOUT_SECONDS, user_agent: str | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent or _yahoo_ua})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_yahoo_chart(ticker: str, use_cache: bool = True) -> Dict[str, Any]:
    """Scrape public Yahoo Finance chart endpoint (no API key required)."""
    key = ticker.upper()
    if use_cache:
        hit, cached = _chart_cache.get(key)
        if hit:
            return cached

    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}?interval=1d&range=1y"
    try:
        raw = json.loads(_get(url).decode("utf-8"))
        meta = raw["chart"]["result"][0]["meta"]
        result = {
            "live": True,
            "current_price": meta.get("regularMarketPrice"),
            "previous_close": meta.get("chartPreviousClose"),
            "52_week_high": meta.get("fiftyTwoWeekHigh"),
            "52_week_low": meta.get("fiftyTwoWeekLow"),
            "currency": meta.get("currency"),
            "exchange": meta.get("exchangeName"),
            "source": url,
        }
    except Exception as exc:
        return {"live": False, "error": str(exc), "source": url}

    # Cache only live data: a transient 429/5xx must not stick for the TTL.
    if result.get("live"):
        _chart_cache.set(key, result)
    return result


def fetch_news_rss(ticker: str, limit: int = 5) -> List[Dict[str, str]]:
    """Scrape public Yahoo Finance RSS headlines (no API key required)."""
    url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={urllib.parse.quote(ticker)}&region=US&lang=en-US"
    try:
        xml_bytes = _get(url)
        root = ET.fromstring(xml_bytes)
        items = []
        for item in root.findall(".//item")[:limit]:
            title = item.findtext("title") or ""
            link = item.findtext("link") or ""
            pub_date = item.findtext("pubDate") or ""
            items.append({"title": title.strip(), "link": link.strip(), "published": pub_date.strip()})
        return items
    except Exception as exc:
        return [{"title": f"RSS fetch failed: {exc}", "link": url, "published": ""}]


def fetch_sec_filings(ticker: str, limit: int = 5) -> Dict[str, Any]:
    """Scrape public SEC EDGAR company_tickers.json & submissions JSON (no API key required)."""
    tickers_url = "https://www.sec.gov/files/company_tickers.json"
    ua = _sec_user_agent()
    try:
        tickers_data = json.loads(_get(tickers_url, user_agent=ua).decode("utf-8"))
        cik_str = None
        company_title = None
        for entry in tickers_data.values():
            if str(entry.get("ticker", "")).upper() == ticker.upper():
                cik_str = str(entry["cik_str"]).zfill(10)
                company_title = entry.get("title")
                break
        if not cik_str:
            return {"live": False, "error": f"CIK not found for {ticker}", "source": tickers_url}

        sub_url = f"https://data.sec.gov/submissions/CIK{cik_str}.json"
        sub_data = json.loads(_get(sub_url, user_agent=ua).decode("utf-8"))
        recent = sub_data.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        dates = recent.get("filingDate", [])
        accessions = recent.get("accessionNumber", [])
        docs = recent.get("primaryDocument", [])

        filings = []
        for form, date, acc, doc in zip(forms, dates, accessions, docs):
            if form in ("10-K", "10-Q", "8-K"):
                acc_no_dash = acc.replace("-", "")
                doc_url = f"https://www.sec.gov/Archives/edgar/data/{int(cik_str)}/{acc_no_dash}/{doc}"
                filings.append({"form": form, "date": date, "url": doc_url})
                if len(filings) >= limit:
                    break

        return {
            "live": True,
            "company_name": company_title,
            "cik": cik_str,
            "recent_filings": filings,
            "source": sub_url,
        }
    except Exception as exc:
        return {"live": False, "error": str(exc), "source": tickers_url}