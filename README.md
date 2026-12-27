# Stock Swarm

A modular multi-agent system for equity research and stock cherry-picking, exposed via CLI and a stateless Streamable HTTP MCP server (`mcp` 2.x `MCPServer`).

## Folder Structure

- `main.py`: CLI entry point (`python3 main.py <TICKER>`)
- `mcp_server.py`: MCP server (`stock_swarm`) exposing `run_stock_swarm`, `get_market_data`, `get_peer_comparison`, `get_ir_filings`, `find_investment_opportunities`, plus `/healthz`
- `Dockerfile`: Root container image used by Cloud Run and Cloud Build (runs non-root on `$PORT`, default `8080`)
- `cloudbuild.yaml`: Cloud Build pipeline (test, build, push, deploy privately to Cloud Run)
- `.github/workflows/ci.yml`: GitHub Actions workflow validating tests, Docker image boot + `/mcp`, and Terraform
- `config/settings.py`: Shared configuration (`OUTPUT_DIR`, `HTTP_TIMEOUT_SECONDS`, `CHART_CACHE_TTL`, `SCRAPER_USER_AGENT`, `MAX_WORKERS`, `MAX_CANDIDATE_WORKERS`)
- `agents/`:
  - `base.py`: `BaseAgent` interface and `AgentResult` schema
  - `orchestrator.py`: Dispatches sub-agents in parallel, then `OpportunityFinderAgent`, and writes `output/<TICKER>/report.md` and `overview.html`
  - `market_data.py`: Past activity, recent news (Yahoo Finance RSS), and upcoming event checkpoints
  - `peer_comparison.py`: Positioning, dividend profile, and market share benchmarks vs. peers
  - `ir_presentation.py`: Latest SEC EDGAR filings (`10-K`, `10-Q`, `8-K`) and IR themes
  - `opportunity_finder.py`: Screens US and European candidates informed by `PeerComparisonAgent`
- `utils/data_fetcher.py`: Free public web scrapers (Yahoo Finance chart/RSS, SEC EDGAR; no API keys required)
- `infra/`: Terraform configuration for private Cloud Run (`main.tf`, `variables.tf`, `outputs.tf`)
- `tests/test_swarm.py`: Mocked unit tests and stateless Streamable HTTP MCP protocol tests

## Local Usage & Testing

```bash
pip install -r requirements-dev.txt
pytest -v
python3 main.py AAPL
```

Run the MCP server locally:
```bash
# Streamable HTTP (Cloud Run mode)
python3 mcp_server.py --transport streamable-http --host 0.0.0.0 --port 8080

# stdio (local MCP clients)
python3 mcp_server.py
```

## Agents

No LLM calls: every agent is a deterministic scraper. `OrchestratorAgent` validates the ticker, runs the three research agents in parallel (bounded by `MAX_WORKERS`), then runs `OpportunityFinderAgent` with the peer result, aggregates the outcomes, writes `output/<TICKER>/report.md` and `overview.html`, and returns `success`, `degraded`, or `error`.

| Agent | What it does | Result |
| --- | --- | --- |
| `OrchestratorAgent` | Coordinates the run: dispatches `MarketDataAgent`, `PeerComparisonAgent`, and `IRPresentationAgent` in parallel, then `OpportunityFinderAgent`; decides the run status and writes the report. | `success` / `degraded` / `error` |
| `MarketDataAgent` | Core data: live quote (price, previous close, 52-week high/low, currency, exchange) plus up to 5 Yahoo RSS news items. | `error` when there is no live price, which makes the whole run `error` with no report; otherwise `success` |
| `PeerComparisonAgent` | Baseline quote data plus positioning, dividend, and market-share guidance used to frame the watchlist screen. It does not fetch valuation or dividend figures — those are prompts for the analyst. | `success` |
| `IRPresentationAgent` | Resolves the company/CIK on SEC EDGAR and lists up to 5 recent 10-K/10-Q/8-K filings; supplies the company name and filing table. | `success` |
| `OpportunityFinderAgent` | Screens the six-name US/EU watchlist (MSFT, NVDA, GOOGL, ASML.AS, SAP.DE, MC.PA) excluding the target, with a bounded thread pool, and classifies each candidate by 52-week range position: ≤35% "Potential Value / Pullback", ≥80% "Momentum / Near 52W High", otherwise "Neutral". | `success` |

**Reliability note:** the orchestrator marks a run `degraded` when a non-core agent raises or when market data is missing. Agents that swallow upstream errors internally (news RSS, SEC lookups, peer quotes) can still return `success` with an empty section — check those sections rather than relying on status alone.

## Response Contract

`run_stock_swarm` returns a JSON envelope with an explicit status, so a caller never has to guess whether a report is real:

- `status: "success"` — core market data retrieved; the report contains prices and filings.
- `status: "degraded"` — the report is usable but at least one non-core source (e.g. SEC filings) is unavailable. `errors` names the agents that failed; the report opens with a **Status: DEGRADED** banner in both the markdown and HTML output.
- `status: "error"` — market data (price / 52-week range) could not be retrieved. `report_markdown` is `null` and no report is written: the swarm fails instead of returning an N/A-filled document that looks like a verdict.

A degraded run still writes a report; an error run does not. Both are distinguishable from the envelope without parsing the body.

## Cloud Run & Google AI Studio Networking Note

- **Private Cloud Run (`ingress = "INGRESS_TRAFFIC_INTERNAL_ONLY"`)** blocks *all* traffic from the public internet—including the **Google AI Studio website** (`aistudio.google.com`) and Google's managed Gemini API servers, which run outside your project VPC.
- **How to keep it unexposed while using Gemini:**
  1. **Internal / Proxy (default in `infra/main.tf`):** Keep `INGRESS_TRAFFIC_INTERNAL_ONLY` and no `allUsers` IAM binding. Call it from inside your GCP VPC (or locally via `gcloud run services proxy <service> --region=<region>`) from a client/script using the `google-genai` SDK with an IAM ID token.
  2. **IAM-authenticated only (`INGRESS_TRAFFIC_ALL`, no `allUsers`):** Blocks anonymous internet traffic (`403`), but note that the AI Studio web UI does not automatically mint/rotate short-lived GCP OIDC ID tokens for `roles/run.invoker`.
  3. **Gemini API Managed Agents / Interactions API (`mcp_server` tool):** Requires an HTTPS endpoint reachable from Google's sandbox (not `INGRESS_TRAFFIC_INTERNAL_ONLY`), with an app-layer credential/bearer header managed via Gemini credentials.
- **Optional hardening env vars:**
  - `ALLOWED_HOSTS`: Comma-separated Host header allowlist for DNS rebinding protection (e.g. `*.a.run.app,localhost:*`).
  - `MCP_BEARER_TOKEN`: If set, every `/mcp` request must send `Authorization: Bearer <token>`; otherwise the server logs a warning and `/mcp` is unauthenticated. Set this when the service is reachable outside your VPC (Gemini Managed Agents, AI Studio). Supply it from Secret Manager, not the repo.
  - `HTTP_TIMEOUT_SECONDS`: Per-request upstream timeout (default `10`).
  - `CHART_CACHE_TTL`: Seconds chart data is reused to dedupe concurrent callers (default `60`, `0` disables).
  - `MAX_CANDIDATE_WORKERS`: Bounded parallelism in the opportunity screen (default `3`).
  - `SEC_USER_AGENT`: Contact-bearing User-Agent for SEC EDGAR; the fallback identifies the repo instead of using a placeholder address.
  - `OUTPUT_DIR`: Directory for generated reports (defaults to `/tmp/stock_swarm_output` in Docker).

## Deploy with Terraform

```bash
cd infra
terraform init
terraform plan \
  -var="project_id=<YOUR_GCP_PROJECT_ID>" \
  -var="image=europe-west1-docker.pkg.dev/<YOUR_GCP_PROJECT_ID>/cloud-run-source-deploy/xavierxxd-cherry_pickers/mcp-cherry-pickers:latest" \
  -var="create_artifact_registry=false"
terraform apply ...
```
