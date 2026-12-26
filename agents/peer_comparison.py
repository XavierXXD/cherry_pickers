from .base import AgentResult, BaseAgent
from utils.data_fetcher import fetch_yahoo_chart


class PeerComparisonAgent(BaseAgent):
    name = "PeerComparisonAgent"

    def run(self, ticker: str) -> AgentResult:
        ticker = ticker.upper().strip()
        chart = fetch_yahoo_chart(ticker)

        data = {
            "live_data": chart.get("live", False),
            "exchange": chart.get("exchange"),
            "current_price": chart.get("current_price"),
            "52_week_range": {
                "low": chart.get("52_week_low"),
                "high": chart.get("52_week_high"),
            },
            "positioning": f"Compare {ticker} against top sector peers on valuation, margin, and growth",
            "dividend": "Check trailing dividend yield & payout ratio on Yahoo Finance",
            "market_share": "Compare revenue & market cap share vs. primary competitors",
        }

        summary = f"Scraped baseline market metrics (live={chart.get('live')}) for peer comparison of {ticker}."
        return AgentResult(
            agent_name=self.name,
            ticker=ticker,
            status="success",
            summary=summary,
            data=data,
            sources=[chart.get("source", "")],
        )
