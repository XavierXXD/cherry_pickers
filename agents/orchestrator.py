from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List
import json

from config.settings import MAX_WORKERS, OUTPUT_DIR
from .base import AgentResult, BaseAgent
from .market_data import MarketDataAgent
from .peer_comparison import PeerComparisonAgent
from .ir_presentation import IRPresentationAgent


class OrchestratorAgent(BaseAgent):
    name = "OrchestratorAgent"

    def __init__(self, subagents: List[BaseAgent] | None = None) -> None:
        self.subagents: List[BaseAgent] = subagents or [
            MarketDataAgent(),
            PeerComparisonAgent(),
            IRPresentationAgent(),
        ]

    def run(self, ticker: str) -> AgentResult:
        ticker = ticker.upper().strip()
        results: List[AgentResult] = []

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            future_to_agent = {
                executor.submit(agent.run, ticker): agent for agent in self.subagents
            }
            for future in as_completed(future_to_agent):
                agent = future_to_agent[future]
                try:
                    results.append(future.result())
                except Exception as exc:
                    results.append(
                        AgentResult(
                            agent_name=agent.name,
                            ticker=ticker,
                            status="error",
                            summary=f"Failed with error: {exc}",
                        )
                    )

        report_path = self._write_report(ticker, results)
        return AgentResult(
            agent_name=self.name,
            ticker=ticker,
            status="success",
            summary=f"Synthesized {len(results)} sub-agent reports for {ticker} -> {report_path}",
            data={
                "report_path": str(report_path),
                "subagent_results": [r.__dict__ for r in results],
            },
            sources=[r.agent_name for r in results],
        )

    def _write_report(self, ticker: str, results: List[AgentResult]) -> Path:
        ticker_dir = OUTPUT_DIR / ticker
        ticker_dir.mkdir(parents=True, exist_ok=True)
        report_file = ticker_dir / "report.md"

        lines = [f"# Stock Research Swarm Report: {ticker}\n"]
        for res in results:
            lines.append(f"## {res.agent_name} ({res.status})")
            lines.append(f"**Summary:** {res.summary}\n")
            lines.append("```json")
            lines.append(json.dumps(res.data, indent=2))
            lines.append("```\n")

        report_file.write_text("\n".join(lines), encoding="utf-8")
        return report_file
