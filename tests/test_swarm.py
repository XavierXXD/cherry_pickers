from pathlib import Path
from agents.orchestrator import OrchestratorAgent


def test_orchestrator_generates_report(tmp_path, monkeypatch):
    monkeypatch.setattr("agents.orchestrator.OUTPUT_DIR", tmp_path)
    orchestrator = OrchestratorAgent()
    result = orchestrator.run("AAPL")

    assert result.status == "success"
    assert result.ticker == "AAPL"
    report_path = Path(result.data["report_path"])
    assert report_path.exists()
    content = report_path.read_text(encoding="utf-8")
    assert "MarketDataAgent" in content
    assert "PeerComparisonAgent" in content
    assert "IRPresentationAgent" in content
