import asyncio
import json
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


def _dead_chart(ticker: str) -> dict:
    return {"live": False, "error": "connection reset", "source": "x"}


def _call_tool_over_http(client, name: str, arguments: dict) -> dict:
    headers = {
        "Host": "mcp-cherry-pickers-test.a.run.app",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1.0"},
            },
        },
    )
    resp = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _all_mocks_except(monkeypatch, tmp_path, *, market=None, peer=None, ir=None, opportunity=None, ir_side_effect=None):
    """Patch every upstream so a test controls exactly which one fails."""
    monkeypatch.setattr("agents.orchestrator.OUTPUT_DIR", tmp_path)
    return (
        patch("agents.market_data.fetch_yahoo_chart", return_value=market if market is not None else MOCK_CHART),
        patch("agents.market_data.fetch_news_rss", return_value=MOCK_NEWS),
        patch("agents.peer_comparison.fetch_yahoo_chart", return_value=peer if peer is not None else MOCK_CHART),
        patch(
            "agents.ir_presentation.fetch_sec_filings",
            return_value=ir if ir is not None else MOCK_SEC,
            side_effect=ir_side_effect,
        ),
        patch("agents.opportunity_finder.fetch_yahoo_chart", return_value=opportunity if opportunity is not None else MOCK_CHART),
    )


def test_chart_cache_dedupes_repeated_lookups(monkeypatch):
    import utils.data_fetcher as df

    df._chart_cache = df._TTLCache(ttl=60)
    calls = []

    def fake_get(url, timeout=10, user_agent=None):
        calls.append(url)
        return json.dumps(
            {
                "chart": {
                    "result": [
                        {
                            "meta": {
                                "regularMarketPrice": 10.0,
                                "chartPreviousClose": 9.0,
                                "fiftyTwoWeekHigh": 20.0,
                                "fiftyTwoWeekLow": 8.0,
                                "currency": "USD",
                                "exchangeName": "NMS",
                            }
                        }
                    ]
                }
            }
        ).encode()

    monkeypatch.setattr(df, "_get", fake_get)

    assert df.fetch_yahoo_chart("TEST").get("live") is True
    assert df.fetch_yahoo_chart("TEST").get("live") is True
    assert len(calls) == 1, "second lookup should hit the cache, not the network"


def test_failed_chart_lookups_are_not_cached(monkeypatch):
    import utils.data_fetcher as df

    df._chart_cache = df._TTLCache(ttl=60)
    calls = []

    def fake_get(url, timeout=10, user_agent=None):
        calls.append(url)
        raise OSError("429 Too Many Requests")

    monkeypatch.setattr(df, "_get", fake_get)

    assert df.fetch_yahoo_chart("FAIL").get("live") is False
    assert df.fetch_yahoo_chart("FAIL").get("live") is False
    assert len(calls) == 2, "a failed lookup must not be cached for the TTL"


def test_sec_user_agent_never_uses_example_com(monkeypatch):
    import utils.data_fetcher as df

    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    fallback = df._sec_user_agent()
    assert "example.com" not in fallback
    assert "cherry_pickers" in fallback

    monkeypatch.setenv("SEC_USER_AGENT", "Research Bot <research@example.org>")
    assert df._sec_user_agent() == "Research Bot <research@example.org>"


def test_orchestrator_degraded_when_non_core_agent_fails(tmp_path, monkeypatch):
    patches = _all_mocks_except(monkeypatch, tmp_path, ir_side_effect=RuntimeError("SEC down"))
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        result = OrchestratorAgent().run("AAPL")

    assert result.status == "degraded"
    assert result.data["degraded"] is True
    assert "IRPresentationAgent" in result.data["errors"]
    assert result.data["report_markdown"]


def test_orchestrator_error_when_market_data_unavailable(tmp_path, monkeypatch):
    patches = _all_mocks_except(
        monkeypatch,
        tmp_path,
        market=_dead_chart("AAPL"),
        peer=_dead_chart("AAPL"),
        opportunity=_dead_chart("AAPL"),
    )
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        result = OrchestratorAgent().run("AAPL")

    assert result.status == "error"
    assert "MarketDataAgent" in result.data["errors"]
    assert result.data["report_markdown"] is None
    assert not (tmp_path / "AAPL").exists(), "an error run must not write a report"


def test_success_report_has_no_status_banner(tmp_path, monkeypatch):
    patches = _all_mocks_except(monkeypatch, tmp_path)
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        result = OrchestratorAgent().run("AAPL")

    assert result.status == "success"
    assert "Status:" not in result.data["report_markdown"]
    assert 'class="status-banner"' not in Path(result.data["html_path"]).read_text(encoding="utf-8")


def test_mcp_run_stock_swarm_errors_without_market_data(tmp_path, monkeypatch):
    monkeypatch.setattr("agents.orchestrator.OUTPUT_DIR", tmp_path)
    app = mcp_server.mcp.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=mcp_server._build_transport_security(),
        host="0.0.0.0",
    )
    with TestClient(app) as client:
        with (
            patch("agents.market_data.fetch_yahoo_chart", return_value=_dead_chart("AAPL")),
            patch("agents.market_data.fetch_news_rss", return_value=MOCK_NEWS),
            patch("agents.peer_comparison.fetch_yahoo_chart", return_value=_dead_chart("AAPL")),
            patch("agents.ir_presentation.fetch_sec_filings", return_value=MOCK_SEC),
            patch("agents.opportunity_finder.fetch_yahoo_chart", return_value=_dead_chart("AAPL")),
        ):
            body = _call_tool_over_http(client, "run_stock_swarm", {"ticker": "AAPL"})

    result = body["result"]
    assert result["isError"] is False
    payload = json.loads(result["content"][0]["text"])
    assert payload["status"] == "error"
    assert payload["report_markdown"] is None
    assert "MarketDataAgent" in payload["errors"]


def test_mcp_run_stock_swarm_reports_degraded(tmp_path, monkeypatch):
    monkeypatch.setattr("agents.orchestrator.OUTPUT_DIR", tmp_path)
    app = mcp_server.mcp.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=mcp_server._build_transport_security(),
        host="0.0.0.0",
    )
    with TestClient(app) as client:
        with (
            patch("agents.market_data.fetch_yahoo_chart", return_value=MOCK_CHART),
            patch("agents.market_data.fetch_news_rss", return_value=MOCK_NEWS),
            patch("agents.peer_comparison.fetch_yahoo_chart", return_value=MOCK_CHART),
            patch("agents.ir_presentation.fetch_sec_filings", side_effect=RuntimeError("SEC down")),
            patch("agents.opportunity_finder.fetch_yahoo_chart", return_value=MOCK_CHART),
        ):
            body = _call_tool_over_http(client, "run_stock_swarm", {"ticker": "AAPL"})

    result = body["result"]
    assert result["isError"] is False
    payload = json.loads(result["content"][0]["text"])
    assert payload["status"] == "degraded"
    assert payload["degraded"] is True
    assert "IRPresentationAgent" in payload["errors"]
    assert "Status: DEGRADED" in payload["report_markdown"]
    assert payload["html_path"] and "Status: DEGRADED" in Path(payload["html_path"]).read_text(encoding="utf-8")
