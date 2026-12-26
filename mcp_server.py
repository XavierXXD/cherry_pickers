import argparse
from typing import Any, Dict

from mcp.server.fastmcp import FastMCP

from agents.orchestrator import OrchestratorAgent
from agents.market_data import MarketDataAgent
from agents.peer_comparison import PeerComparisonAgent
from agents.ir_presentation import IRPresentationAgent
from agents.opportunity_finder import OpportunityFinderAgent

mcp = FastMCP("stock-swarm")


@mcp.tool()
def run_stock_swarm(ticker: str) -> Dict[str, Any]:
    """Run the full stock-picking swarm (market data, peer comparison, IR filings) for a ticker."""
    result = OrchestratorAgent().run(ticker)
    return {
        "status": result.status,
        "ticker": result.ticker,
        "summary": result.summary,
        "report_path": result.data.get("report_path"),
        "html_path": result.data.get("html_path"),
        "subagent_results": result.data.get("subagent_results"),
    }


@mcp.tool()
def get_market_data(ticker: str) -> Dict[str, Any]:
    """Fetch past price activity, 52-week range, and recent news for a ticker."""
    result = MarketDataAgent().run(ticker)
    return {"status": result.status, "ticker": result.ticker, "summary": result.summary, "data": result.data}


@mcp.tool()
def get_peer_comparison(ticker: str) -> Dict[str, Any]:
    """Fetch baseline peer comparison metrics for a ticker."""
    result = PeerComparisonAgent().run(ticker)
    return {"status": result.status, "ticker": result.ticker, "summary": result.summary, "data": result.data}


@mcp.tool()
def get_ir_filings(ticker: str) -> Dict[str, Any]:
    """Fetch recent SEC EDGAR filings (10-K, 10-Q, 8-K) and IR themes for a ticker."""
    result = IRPresentationAgent().run(ticker)
    return {"status": result.status, "ticker": result.ticker, "summary": result.summary, "data": result.data}


@mcp.tool()
def find_investment_opportunities(ticker: str) -> Dict[str, Any]:
    """Identify US and European stock opportunities based on peer comparison."""
    result = OpportunityFinderAgent().run(ticker)
    return {"status": result.status, "ticker": result.ticker, "summary": result.summary, "data": result.data}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Stock Swarm MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="MCP transport (stdio for local, streamable-http for remote/AI Studio)",
    )
    parser.add_argument("--host", default="0.0.0.0", help="Host for streamable-http")
    parser.add_argument("--port", type=int, default=8000, help="Port for streamable-http")
    args = parser.parse_args()

    if args.transport == "streamable-http":
        mcp.settings.host = args.host
        mcp.settings.port = args.port
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")
