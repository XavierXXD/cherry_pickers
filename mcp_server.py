import argparse
import os
import re
import secrets
import sys
from typing import Any, Dict

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from agents.ir_presentation import IRPresentationAgent
from agents.market_data import MarketDataAgent
from agents.opportunity_finder import OpportunityFinderAgent
from agents.orchestrator import OrchestratorAgent
from agents.peer_comparison import PeerComparisonAgent

TICKER_RE = re.compile(r"^[A-Za-z0-9._-]{1,15}$")

# Use snake_case server name for compatibility with Gemini API Remote MCP naming rules.
mcp = MCPServer("stock_swarm")


def _validate_ticker(ticker: str) -> str:
    cleaned = ticker.upper().strip()
    if not TICKER_RE.match(cleaned) or ".." in cleaned:
        raise ValueError(f"Invalid ticker symbol: {ticker!r}")
    return cleaned


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(_request: Request) -> Response:
    """Lightweight health check endpoint for Cloud Run probes."""
    return JSONResponse({"status": "ok", "service": "stock_swarm"})


@mcp.tool()
def run_stock_swarm(ticker: str) -> Dict[str, Any]:
    """Run the full stock-picking swarm (market data, peer comparison, IR filings, opportunities) for a ticker."""
    cleaned = _validate_ticker(ticker)
    result = OrchestratorAgent().run(cleaned)
    if result.status == "error":
        # The MCP layer rewrites tool exceptions into a generic error, so return
        # a structured envelope: the caller can branch on status/errors without
        # parsing prose, and no N/A-filled report is sent.
        return {
            "status": "error",
            "degraded": False,
            "errors": result.data.get("errors") or ["MarketDataAgent"],
            "ticker": cleaned,
            "summary": f"Market data unavailable for {cleaned}; no report returned.",
            "report_markdown": None,
            "report_path": None,
            "html_path": None,
            "subagent_results": result.data.get("subagent_results", []),
        }
    return {
        "status": result.status,
        "degraded": bool(result.data.get("degraded")),
        "errors": result.data.get("errors", []),
        "ticker": result.ticker,
        "summary": result.summary,
        "report_path": result.data.get("report_path"),
        "html_path": result.data.get("html_path"),
        "report_markdown": result.data.get("report_markdown"),
        "subagent_results": result.data.get("subagent_results"),
    }


@mcp.tool()
def get_market_data(ticker: str) -> Dict[str, Any]:
    """Fetch past price activity, 52-week range, and recent news for a ticker."""
    cleaned = _validate_ticker(ticker)
    result = MarketDataAgent().run(cleaned)
    return {"status": result.status, "ticker": result.ticker, "summary": result.summary, "data": result.data}


@mcp.tool()
def get_peer_comparison(ticker: str) -> Dict[str, Any]:
    """Fetch baseline peer comparison metrics for a ticker."""
    cleaned = _validate_ticker(ticker)
    result = PeerComparisonAgent().run(cleaned)
    return {"status": result.status, "ticker": result.ticker, "summary": result.summary, "data": result.data}


@mcp.tool()
def get_ir_filings(ticker: str) -> Dict[str, Any]:
    """Fetch recent SEC EDGAR filings (10-K, 10-Q, 8-K) and IR themes for a ticker."""
    cleaned = _validate_ticker(ticker)
    result = IRPresentationAgent().run(cleaned)
    return {"status": result.status, "ticker": result.ticker, "summary": result.summary, "data": result.data}


@mcp.tool()
def find_investment_opportunities(ticker: str) -> Dict[str, Any]:
    """Identify US and European stock opportunities based on peer comparison."""
    cleaned = _validate_ticker(ticker)
    result = OpportunityFinderAgent().run(cleaned)
    return {"status": result.status, "ticker": result.ticker, "summary": result.summary, "data": result.data}


def _build_transport_security() -> TransportSecuritySettings:
    """Build DNS-rebinding protection settings.

    When ALLOWED_HOSTS is set (comma-separated, e.g. '*.a.run.app,localhost:*'),
    enforce strict Host validation. Otherwise allow all hosts so Cloud Run
    internal/regional hostnames and proxies work out of the box.
    """
    raw_hosts = os.environ.get("ALLOWED_HOSTS", "").strip()
    if raw_hosts:
        allowed_hosts = [h.strip() for h in raw_hosts.split(",") if h.strip()]
        return TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=allowed_hosts,
            validate_origin=False,
        )
    return TransportSecuritySettings(enable_dns_rebinding_protection=False)


def _bearer_auth_middleware(token: str):
    """Starlette middleware requiring a bearer token on /mcp.

    Required when the endpoint is reachable outside the Cloud Run VPC (e.g.
    Gemini Managed Agents): Cloud Run IAM cannot authenticate Google's managed
    servers, so the token has to be checked in the app.
    """

    class _BearerAuth(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next):
            if request.url.path.rstrip("/") == "/mcp":
                header = request.headers.get("authorization", "")
                provided = header[7:].strip() if header.startswith("Bearer ") else ""
                if not provided or not secrets.compare_digest(provided.encode(), token.encode()):
                    return JSONResponse(
                        {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32001, "message": "unauthorized"},
                        },
                        status_code=401,
                    )
            return await call_next(request)

    return _BearerAuth


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Stock Swarm MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="MCP transport (stdio for local, streamable-http for remote/Cloud Run)",
    )
    parser.add_argument("--host", default="0.0.0.0", help="Host for streamable-http")
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", "8080")),
        help="Port for streamable-http (defaults to $PORT or 8080)",
    )
    args = parser.parse_args()

    if args.transport == "streamable-http":
        token = os.environ.get("MCP_BEARER_TOKEN", "").strip()
        app = mcp.streamable_http_app(
            stateless_http=True,
            json_response=True,
            transport_security=_build_transport_security(),
            host=args.host,
        )
        if token:
            app.add_middleware(_bearer_auth_middleware(token))
        else:
            print(
                "WARNING: MCP_BEARER_TOKEN is not set; /mcp is unauthenticated. "
                "Set it whenever this endpoint is reachable outside your VPC.",
                file=sys.stderr,
            )
        uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    else:
        mcp.run(transport="stdio")
