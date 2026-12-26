# Stock Swarm

A modular multi-agent system for equity research and stock cherry-picking.

## Folder Structure

- `main.py`: CLI entry point (`python3 main.py <TICKER>`)
- `config/settings.py`: Shared configuration (worker count, timeouts, output directory)
- `agents/`:
  - `base.py`: `BaseAgent` interface and `AgentResult` schema
  - `orchestrator.py`: Lead agent that dispatches sub-agents in parallel and synthesizes `output/<TICKER>/report.md`
  - `market_data.py`: Past activity, recent news, and upcoming products/events
  - `peer_comparison.py`: Positioning, dividend profile, and market share vs. peers
  - `ir_presentation.py`: Latest corporate IR & investor presentation checkpoints
- `utils/data_fetcher.py`: Live `yfinance` fetcher with offline fallback
- `output/`: Generated per-ticker markdown & HTML reports
- `tests/test_swarm.py`: Unit and integration tests
- `mcp_server.py`: MCP server exposing `run_stock_swarm`, `get_market_data`, `get_peer_comparison`, and `get_ir_filings`

## MCP Server (Google AI Studio / MCP Clients)

Install dependencies:
```bash
pip install -r requirements.txt
```

Run over **Streamable HTTP** (for remote/web clients like Google AI Studio):
```bash
python3 mcp_server.py --transport streamable-http --port 8000
```

Run over **stdio** (for local MCP clients):
```bash
python3 mcp_server.py
```
