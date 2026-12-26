from .base import AgentResult, BaseAgent
from utils.data_fetcher import fetch_news_rss, fetch_yahoo_chart


class MarketDataAgent(BaseAgent):
    name = "MarketDataAgent"

    def run(self, ticker: str) -> AgentResult:
        ticker = ticker.upper().strip()
        chart = fetch_yahoo_chart(ticker)
        news = fetch_news_rss(ticker, limit=5)

        data = {
            "live_data": chart.get("live", False),
            "past_activity": {
                "current_price": chart.get("current_price"),
                "previous_close": chart.get("previous_close"),
                "52_week_high": chart.get("52_week_high"),
                "52_week_low": chart.get("52_week_low"),
                "currency": chart.get("currency"),
                "exchange": chart.get("exchange"),
            },
            "recent_news": news,
            "upcoming_events": [
                "Next quarterly earnings release (check IR / Yahoo Finance calendar)",
                "Upcoming product/roadmap announcements",
            ],
        }

        summary = (
            f"Scraped market activity (live={chart.get('live')}) and {len(news)} news items for {ticker}."
        )
        return AgentResult(
            agent_name=self.name,
            ticker=ticker,
            status="success",
            summary=summary,
            data=data,
            sources=[chart.get("source", ""), "Yahoo Finance RSS"],
        )
