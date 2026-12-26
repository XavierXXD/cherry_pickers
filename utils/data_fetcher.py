import json
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
import os
from typing import Any, Dict, List

USER_AGENT = os.environ.get("SCRAPER_USER_AGENT", "StockSwarmResearch/1.0 (contact@example.com)")


def _get(url: str, timeout: int = 10) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_yahoo_chart(ticker: str) -> Dict[str, Any]:
    """Scrape public Yahoo Finance chart endpoint (no API key required)."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}?interval=1d&range=1y"
    try:
        raw = json.loads(_get(url).decode("utf-8"))
        meta = raw["chart"]["result"][0]["meta"]
        return {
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
    try:
        tickers_data = json.loads(_get(tickers_url).decode("utf-8"))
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
        sub_data = json.loads(_get(sub_url).decode("utf-8"))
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
