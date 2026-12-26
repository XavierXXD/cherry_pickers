from .base import AgentResult, BaseAgent
from utils.data_fetcher import fetch_yfinance_info


class MarketDataAgent(BaseAgent):
    name = "MarketDataAgent"

    def run(self, ticker: str) -> AgentResult:
        ticker = ticker.upper().strip()
        raw = fetch_yfinance_info(ticker)
        info = raw.get("info", {})
        news = raw.get("news", [])

        price = info.get("currentPrice")
        high_52 = info.get("fiftyTwoWeekHigh")
        low_52 = info.get("fiftyTwoWeekLow")

        headlines = [
            item.get("title", "Untitled") for item in news[:5] if isinstance(item, dict)
        ]

        data = {
            "live_data": raw.get("live", False),
            "past_activity": {
                "current_price": price,
                "52_week_high": high_52,
                "52_week_low": low_52,
            },
            "recent_news": headlines or ["No live headlines fetched; check financial news feed."],
            "upcoming_events": [
                "Next quarterly earnings release",
                "Upcoming product/roadmap announcements",
            ],
        }

        summary = (
            f"Collected market activity, {len(data['recent_news'])} news items, "
            f"and upcoming event placeholders for {ticker}."
        )
        return AgentResult(
            agent_name=self.name,
            ticker=ticker,
            status="success",
            summary=summary,
            data=data,
            sources=["yfinance" if raw.get("live") else "fallback-template"],
        )
