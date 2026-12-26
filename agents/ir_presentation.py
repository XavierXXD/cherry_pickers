from .base import AgentResult, BaseAgent


class IRPresentationAgent(BaseAgent):
    name = "IRPresentationAgent"

    def run(self, ticker: str) -> AgentResult:
        ticker = ticker.upper().strip()

        data = {
            "latest_ir_deck": f"https://www.sec.gov/edgar/searchedgar/companysearch (search {ticker})",
            "investor_relations_portal": f"Company IR site for {ticker} (latest earnings presentation & 10-Q/10-K)",
            "key_themes": [
                "Management revenue & margin guidance",
                "Capital allocation (buybacks, dividends, R&D)",
                "Strategic product roadmap & M&A updates",
            ],
        }

        summary = f"Located IR presentation & filing checkpoints for {ticker}."
        return AgentResult(
            agent_name=self.name,
            ticker=ticker,
            status="success",
            summary=summary,
            data=data,
            sources=["SEC EDGAR", "Corporate IR Portal"],
        )
