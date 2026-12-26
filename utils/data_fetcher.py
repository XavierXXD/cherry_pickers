from typing import Any, Dict


def fetch_yfinance_info(ticker: str) -> Dict[str, Any]:
    """
    Attempt to fetch live market data via yfinance if installed.
    Falls back to a structured placeholder when offline or unavailable.
    """
    try:
        import yfinance as yf  # type: ignore

        stock = yf.Ticker(ticker)
        info = stock.info or {}
        if info:
            return {"live": True, "info": info, "news": getattr(stock, "news", [])}
    except Exception:
        pass

    return {
        "live": False,
        "info": {
            "shortName": f"{ticker} Corp.",
            "sector": "Technology",
            "currentPrice": None,
            "fiftyTwoWeekHigh": None,
            "fiftyTwoWeekLow": None,
            "dividendYield": None,
            "marketCap": None,
        },
        "news": [],
    }
