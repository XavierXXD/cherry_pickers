from .base import AgentResult, BaseAgent
from utils.data_fetcher import fetch_sec_filings


class IRPresentationAgent(BaseAgent):
    name = "IRPresentationAgent"

    def run(self, ticker: str) -> AgentResult:
        ticker = ticker.upper().strip()
        sec = fetch_sec_filings(ticker, limit=5)

        data = {
            "live_data": sec.get("live", False),
            "company_name": sec.get("company_name"),
            "cik": sec.get("cik"),
            "recent_sec_filings": sec.get("recent_filings", []),
            "key_themes": [
                "Management revenue & margin guidance",
                "Capital allocation (buybacks, dividends, R&D)",
                "Strategic product roadmap & M&A updates",
            ],
        }

        summary = (
            f"Scraped SEC EDGAR filings (live={sec.get('live')}, "
            f"count={len(data['recent_sec_filings'])}) for {ticker}."
        )
        return AgentResult(
            agent_name=self.name,
            ticker=ticker,
            status="success",
            summary=summary,
            data=data,
            sources=[sec.get("source", "https://www.sec.gov")],
        )
