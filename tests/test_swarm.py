import asyncio
from pathlib import Path
from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

import mcp_server
from agents.orchestrator import OrchestratorAgent


MOCK_CHART = {
    "live": True,
    "current_price": 345.67,
    "previous_close": 273.81,
    "52_week_high": 360.83,
    "52_week_low": 243.42,
    "currency": "USD",
    "exchange": "NMS",
    "source": "https://example.test/chart",
}

MOCK_NEWS = [
    {
        "title": "Sample Headline",
        "link": "https://example.test/news/1",
        "published": "Sat, 26 Dec 2026 14:00:00 +0000",
    }
]

MOCK_SEC = {
    "live": True,
    "company_name": "Apple Inc.",
    "cik": "0000320193",
    "recent_filings": [
        {
            "form": "10-K",
            "date": "2026-11-03",
            "url": "https://www.sec.gov/Archives/edgar/data/320193/example.htm",
        }
    ],
    "source": "https://data.sec.gov/submissions/CIK0000320193.json",
}


def test_orchestrator_generates_formatted_reports(tmp_path, monkeypatch):
    monkeypatch.setattr("agents.orchestrator.OUTPUT_DIR", tmp_path)
    with (
        patch("agents.market_data.fetch_yahoo_chart", return_value=MOCK_CHART),
        patch("agents.market_data.fetch_news_rss", return_value=MOCK_NEWS),
        patch("agents.peer_comparison.fetch_yahoo_chart", return_value=MOCK_CHART),
        patch("agents.ir_presentation.fetch_sec_filings", return_value=MOCK_SEC),
        patch("agents.opportunity_finder.fetch_yahoo_chart", return_value=MOCK_CHART),
    ):
        result = OrchestratorAgent().run("AAPL")

    assert result.status == "success"
    assert result.ticker == "AAPL"
    assert len(result.data["subagent_results"]) == 4

    report_path = Path(result.data["report_path"])
    html_path = Path(result.data["html_path"])
    assert report_path.exists()
    assert html_path.exists()

    md_content = report_path.read_text(encoding="utf-8")
    assert "Apple Inc. (AAPL)" in md_content
    assert "345.67 USD" in md_content
    assert "Sample Headline" in md_content
    assert "10-K" in md_content
    assert result.data["report_markdown"] == md_content

    html_content = html_path.read_text(encoding="utf-8")
    assert "Apple Inc. (AAPL)" in html_content
    assert "345.67 USD" in html_content


def test_ticker_validation_blocks_path_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr("agents.orchestrator.OUTPUT_DIR", tmp_path)
    with pytest.raises(ValueError, match="Invalid ticker"):
        OrchestratorAgent().run("../../etc/passwd")

    with pytest.raises(ValueError, match="Invalid ticker"):
        mcp_server._validate_ticker("../AAPL")


def test_mcp_server_name_is_snake_case_and_registers_tools():
    assert "-" not in mcp_server.mcp.name
    assert mcp_server.mcp.name == "stock_swarm"

    tools = asyncio.run(mcp_server.mcp.list_tools())
    tool_names = {tool.name for tool in tools}
    assert tool_names == {
        "run_stock_swarm",
        "get_market_data",
        "get_peer_comparison",
        "get_ir_filings",
        "find_investment_opportunities",
    }


def test_mcp_healthz_and_streamable_http_stateless():
    app = mcp_server.mcp.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=mcp_server._build_transport_security(),
        host="0.0.0.0",
    )
    headers = {
        "Host": "mcp-cherry-pickers-test.a.run.app",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    with TestClient(app) as client:
        health = client.get("/healthz", headers={"Host": "mcp-cherry-pickers-test.a.run.app"})
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "service": "stock_swarm"}

        init_resp = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "ci-test", "version": "1.0.0"},
                },
            },
        )
        assert init_resp.status_code == 200
        assert init_resp.json()["result"]["serverInfo"]["name"] == "stock_swarm"

        tools_resp = client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        assert tools_resp.status_code == 200
        names = {t["name"] for t in tools_resp.json()["result"]["tools"]}
        assert "run_stock_swarm" in names
        assert "find_investment_opportunities" in names
