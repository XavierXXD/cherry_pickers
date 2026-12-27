from typing import Any, Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor

from .base import AgentResult, BaseAgent
from .peer_comparison import PeerComparisonAgent
from config.settings import MAX_CANDIDATE_WORKERS
from utils.data_fetcher import fetch_yahoo_chart

US_EU_WATCHLIST: Dict[str, List[Dict[str, str]]] = {
    "US": [
        {"ticker": "MSFT", "exchange": "NASDAQ", "region": "US"},
        {"ticker": "NVDA", "exchange": "NASDAQ", "region": "US"},
        {"ticker": "GOOGL", "exchange": "NASDAQ", "region": "US"},
    ],
    "EU": [
        {"ticker": "ASML.AS", "exchange": "Euronext Amsterdam", "region": "Europe"},
        {"ticker": "SAP.DE", "exchange": "XETRA (Frankfurt)", "region": "Europe"},
        {"ticker": "MC.PA", "exchange": "Euronext Paris", "region": "Europe"},
    ],
}


class OpportunityFinderAgent(BaseAgent):
    name = "OpportunityFinderAgent"

    def run(self, ticker: str, peer_result: Optional[AgentResult] = None) -> AgentResult:
        ticker = ticker.upper().strip()
        if peer_result is None:
            peer_result = PeerComparisonAgent().run(ticker)

        peer_data = peer_result.data if peer_result else {}
        jobs = [
            item
            for candidates in US_EU_WATCHLIST.values()
            for item in candidates
            if item["ticker"] != ticker
        ]

        def _candidate(item: Dict[str, str]) -> Dict[str, Any]:
            chart = fetch_yahoo_chart(item["ticker"])
            price = chart.get("current_price")
            low_52 = chart.get("52_week_low")
            high_52 = chart.get("52_week_high")

            # Simple range-position signal: closer to 52w low = potential value/entry
            range_pct = None
            signal = "Neutral"
            if price and low_52 and high_52 and high_52 > low_52:
                range_pct = round(((price - low_52) / (high_52 - low_52)) * 100, 1)
                if range_pct <= 35:
                    signal = "Potential Value / Pullback"
                elif range_pct >= 80:
                    signal = "Momentum / Near 52W High"

            return {
                "ticker": item["ticker"],
                "region": item["region"],
                "exchange": item["exchange"],
                "current_price": price,
                "currency": chart.get("currency"),
                "52_week_range_pct": range_pct,
                "signal": signal,
                "live_data": chart.get("live", False),
            }

        # Parallel but bounded: these are unofficial endpoints, so don't fan out
        # to the whole watchlist at once. executor.map preserves candidate order.
        with ThreadPoolExecutor(max_workers=max(1, MAX_CANDIDATE_WORKERS)) as executor:
            opportunities = list(executor.map(_candidate, jobs))

        summary = (
            f"Identified {len(opportunities)} US & European investment candidates "
            f"informed by {peer_result.agent_name} for {ticker}."
        )
        return AgentResult(
            agent_name=self.name,
            ticker=ticker,
            status="success",
            summary=summary,
            data={
                "based_on_peer_exchange": peer_data.get("exchange"),
                "opportunities": opportunities,
            },
            sources=["Yahoo Finance Public Chart (US & EU)", peer_result.agent_name],
        )
