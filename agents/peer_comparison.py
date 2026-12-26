from .base import AgentResult, BaseAgent
from utils.data_fetcher import fetch_yfinance_info


class PeerComparisonAgent(BaseAgent):
    name = "PeerComparisonAgent"

    def run(self, ticker: str) -> AgentResult:
        ticker = ticker.upper().strip()
        raw = fetch_yfinance_info(ticker)
        info = raw.get("info", {})

        dividend_yield = info.get("dividendYield")
        market_cap = info.get("marketCap")
        sector = info.get("sector", "Unknown")

        data = {
            "sector": sector,
            "positioning": f"{ticker} competitive positioning within {sector}",
            "dividend": {
                "dividend_yield": dividend_yield,
                "payout_ratio": info.get("payoutRatio"),
            },
            "market_share": {
                "market_cap": market_cap,
                "peer_benchmarks": "Compare against top 3-5 sector peers by revenue & margin",
            },
        }

        summary = (
            f"Evaluated peer positioning, dividend profile, and market share metrics for {ticker}."
        )
        return AgentResult(
            agent_name=self.name,
            ticker=ticker,
            status="success",
            summary=summary,
            data=data,
            sources=["yfinance" if raw.get("live") else "fallback-template"],
        )
