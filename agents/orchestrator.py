from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List
import html
import re

from config.settings import MAX_WORKERS, OUTPUT_DIR
from .base import AgentResult, BaseAgent
from .market_data import MarketDataAgent
from .peer_comparison import PeerComparisonAgent
from .ir_presentation import IRPresentationAgent
from .opportunity_finder import OpportunityFinderAgent

_TICKER_RE = re.compile(r"^[A-Za-z0-9._-]{1,15}$")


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
        if not _TICKER_RE.match(ticker) or ".." in ticker:
            raise ValueError(f"Invalid ticker symbol: {ticker!r}")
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

        peer_res = next((r for r in results if r.agent_name == "PeerComparisonAgent"), None)
        try:
            results.append(OpportunityFinderAgent().run(ticker, peer_result=peer_res))
        except Exception as exc:
            results.append(
                AgentResult(
                    agent_name=OpportunityFinderAgent.name,
                    ticker=ticker,
                    status="error",
                    summary=f"Failed with error: {exc}",
                )
            )

        market_res = next((r for r in results if r.agent_name == "MarketDataAgent"), None)
        market_data = market_res.data if market_res and market_res.status == "success" else {}
        past_activity = market_data.get("past_activity") or {}
        # A report with no price is not a report: callers must be able to tell
        # "done" apart from "failed silently" without reading the body.
        core_ok = bool(
            market_res
            and market_res.status == "success"
            and market_data.get("live_data")
            and past_activity.get("current_price") is not None
        )
        errors = sorted({r.agent_name for r in results if r.status != "success"})
        if core_ok and not errors:
            status = "success"
        elif core_ok:
            status = "degraded"
        else:
            status = "error"

        if status == "error":
            # No price means nothing to report: do not write an N/A document.
            return AgentResult(
                agent_name=self.name,
                ticker=ticker,
                status="error",
                summary=f"No market data for {ticker}; no report written (failed: {', '.join(errors) or 'core data'}).",
                data={
                    "status": "error",
                    "degraded": False,
                    "errors": errors,
                    "report_markdown": None,
                    "report_path": None,
                    "html_path": None,
                    "subagent_results": [r.__dict__ for r in results],
                },
                sources=[r.agent_name for r in results],
            )

        report_path, html_path = self._write_report(ticker, results, status)
        summary = f"Synthesized {len(results)} sub-agent reports for {ticker} -> {report_path} & {html_path}"
        if status != "success":
            summary = f"[{status}] {summary} (failed: {', '.join(errors) or 'no market data'})"
        return AgentResult(
            agent_name=self.name,
            ticker=ticker,
            status=status,
            summary=summary,
            data={
                "status": status,
                "degraded": status != "success",
                "errors": errors,
                "report_path": str(report_path),
                "html_path": str(html_path),
                "report_markdown": report_path.read_text(encoding="utf-8"),
                "subagent_results": [r.__dict__ for r in results],
            },
            sources=[r.agent_name for r in results],
        )

    def _write_report(
        self, ticker: str, results: List[AgentResult], status: str = "success"
    ) -> tuple[Path, Path]:
        output_root = Path(OUTPUT_DIR)
        ticker_dir = (output_root / ticker).resolve()
        if output_root.resolve() not in ticker_dir.parents:
            raise ValueError(f"Unsafe output path for ticker: {ticker!r}")
        ticker_dir.mkdir(parents=True, exist_ok=True)
        report_file = ticker_dir / "report.md"
        html_file = ticker_dir / "overview.html"

        by_name: Dict[str, AgentResult] = {r.agent_name: r for r in results}
        market = by_name.get("MarketDataAgent")
        peer = by_name.get("PeerComparisonAgent")
        ir = by_name.get("IRPresentationAgent")

        m_data = market.data if market else {}
        p_data = peer.data if peer else {}
        i_data = ir.data if ir else {}

        past = m_data.get("past_activity", {})
        company = i_data.get("company_name") or ticker
        price = past.get("current_price")
        prev_close = past.get("previous_close")
        high_52 = past.get("52_week_high")
        low_52 = past.get("52_week_low")
        currency = past.get("currency") or "USD"
        exchange = past.get("exchange") or p_data.get("exchange") or "—"
        news = m_data.get("recent_news", [])
        filings = i_data.get("recent_sec_filings", [])

        # 1. Formatted Markdown Overview
        status_banner_md = (
            f"\n> **Status: {status.upper()}** — some sources are unavailable; "
            "see the API payload `errors` for details.\n"
            if status != "success"
            else ""
        )
        status_banner_html = (
            '<div class="status-banner"><strong>Status: '
            f"{status.upper()}</strong> — some sources are unavailable; "
            "see the API payload for details.</div>"
            if status != "success"
            else ""
        )
        md_lines = [
            f"# {company} ({ticker}) — Overview",
            status_banner_md,
            f"**Exchange:** {exchange} | **Currency:** {currency}\n",
            "## Key Metrics",
            "| Metric | Value |",
            "| :--- | :--- |",
            f"| **Current Price** | {price if price is not None else 'N/A'} {currency} |",
            f"| **Previous Close** | {prev_close if prev_close is not None else 'N/A'} {currency} |",
            f"| **52-Week Low** | {low_52 if low_52 is not None else 'N/A'} {currency} |",
            f"| **52-Week High** | {high_52 if high_52 is not None else 'N/A'} {currency} |",
            f"| **Peer Positioning** | {p_data.get('positioning', 'N/A')} |",
            f"| **Dividend** | {p_data.get('dividend', 'N/A')} |",
            "",
            "## Recent News",
        ]
        for item in news:
            if isinstance(item, dict):
                title = item.get("title", "Untitled")
                link = item.get("link", "")
                pub = item.get("published", "")
                md_lines.append(f"- [{title}]({link}) ({pub})" if link else f"- {title}")
            else:
                md_lines.append(f"- {item}")

        md_lines.extend([
            "",
            "## Latest SEC Filings & IR",
            "| Form | Date | Document |",
            "| :--- | :--- | :--- |",
        ])
        for f in filings:
            md_lines.append(f"| {f.get('form')} | {f.get('date')} | [View Filing]({f.get('url')}) |")

        report_file.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

        # 2. CompaniesMarketCap-style HTML Overview
        news_html = "".join(
            f'<li><a href="{html.escape(item.get("link", "#"))}" target="_blank">{html.escape(item.get("title", ""))}</a>'
            f'<span class="meta">{html.escape(item.get("published", ""))}</span></li>'
            for item in news if isinstance(item, dict)
        )
        filings_html = "".join(
            f'<tr><td><span class="badge">{html.escape(f.get("form", ""))}</span></td>'
            f'<td>{html.escape(f.get("date", ""))}</td>'
            f'<td><a href="{html.escape(f.get("url", "#"))}" target="_blank">Open Filing</a></td></tr>'
            for f in filings
        )

        html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(str(company))} ({html.escape(ticker)}) — Overview</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f5f7fa; color: #1a202c; margin: 0; padding: 24px; }}
    .container {{ max-width: 960px; margin: 0 auto; }}
    .header {{ background: #fff; padding: 24px; border-radius: 12px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); margin-bottom: 20px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; }}
    .status-banner {{ background: #fef3c7; color: #7c2d12; border: 1px solid #fcd34d; padding: 10px 14px; border-radius: 8px; margin-bottom: 16px; font-size: 14px; }}
    .header h1 {{ margin: 0; font-size: 26px; }}
    .sub {{ color: #64748b; font-size: 14px; margin-top: 4px; }}
    .price {{ font-size: 28px; font-weight: 700; color: #0f172a; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; margin-bottom: 20px; }}
    .card {{ background: #fff; padding: 18px; border-radius: 12px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); }}
    .card .label {{ font-size: 12px; text-transform: uppercase; color: #64748b; letter-spacing: 0.04em; }}
    .card .val {{ font-size: 20px; font-weight: 600; margin-top: 6px; }}
    .section {{ background: #fff; padding: 20px 24px; border-radius: 12px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); margin-bottom: 20px; }}
    .section h2 {{ margin-top: 0; font-size: 18px; border-bottom: 1px solid #e2e8f0; padding-bottom: 10px; }}
    ul.news {{ list-style: none; padding: 0; margin: 0; }}
    ul.news li {{ padding: 10px 0; border-bottom: 1px solid #f1f5f9; }}
    ul.news li:last-child {{ border-bottom: none; }}
    ul.news a {{ color: #2563eb; text-decoration: none; font-weight: 500; }}
    ul.news a:hover {{ text-decoration: underline; }}
    .meta {{ display: block; font-size: 12px; color: #64748b; margin-top: 2px; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ text-align: left; padding: 10px 8px; border-bottom: 1px solid #f1f5f9; font-size: 14px; }}
    .badge {{ background: #e0f2fe; color: #0369a1; padding: 3px 8px; border-radius: 6px; font-weight: 600; font-size: 12px; }}
  </style>
</head>
<body>
  <div class="container">
    {status_banner_html}
    <div class="header">
      <div>
        <h1>{html.escape(str(company))} ({html.escape(ticker)})</h1>
        <div class="sub">Exchange: {html.escape(str(exchange))} &middot; Currency: {html.escape(str(currency))}</div>
      </div>
      <div class="price">{price if price is not None else 'N/A'} {html.escape(str(currency))}</div>
    </div>
    <div class="grid">
      <div class="card"><div class="label">Previous Close</div><div class="val">{prev_close if prev_close is not None else 'N/A'} {html.escape(str(currency))}</div></div>
      <div class="card"><div class="label">52-Week Low</div><div class="val">{low_52 if low_52 is not None else 'N/A'} {html.escape(str(currency))}</div></div>
      <div class="card"><div class="label">52-Week High</div><div class="val">{high_52 if high_52 is not None else 'N/A'} {html.escape(str(currency))}</div></div>
    </div>
    <div class="section">
      <h2>Recent News</h2>
      <ul class="news">{news_html}</ul>
    </div>
    <div class="section">
      <h2>Latest SEC Filings &amp; IR</h2>
      <table>
        <thead><tr><th>Form</th><th>Date</th><th>Document</th></tr></thead>
        <tbody>{filings_html}</tbody>
      </table>
    </div>
  </div>
</body>
</html>
"""
        html_file.write_text(html_content, encoding="utf-8")
        return report_file, html_file
