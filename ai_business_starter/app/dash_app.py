from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dash import Dash, Input, Output, State, dcc, html, no_update
from flask import abort, send_from_directory

from ai_business_starter.core.config import Settings, load_settings
from ai_business_starter.core.research import ResearchService
from ai_business_starter.reports.generator import ReportGenerator
from ai_business_starter.storage.sqlite_store import JobStore


EXECUTOR = ThreadPoolExecutor(max_workers=2)


def create_app(settings: Settings | None = None) -> Dash:
    settings = settings or load_settings()
    store = JobStore(settings.database_path)
    reports = ReportGenerator(settings.output_dir)
    service = ResearchService(settings)

    app = Dash(__name__, suppress_callback_exceptions=True, title="AI Business Starter")
    app.layout = html.Div(
        [
            dcc.Location(id="location"),
            dcc.Interval(id="job-poll", interval=2500, n_intervals=0),
            html.Div(id="page"),
        ],
        className="shell",
    )
    app.index_string = _index_string()

    @app.server.route("/download/<job_id>/<path:filename>")
    def download(job_id: str, filename: str):
        job = store.get_job(job_id)
        if not job or not job.get("output_dir"):
            abort(404)
        output_dir = Path(job["output_dir"]).resolve()
        target = (output_dir / filename).resolve()
        if output_dir not in target.parents and target != output_dir:
            abort(403)
        if not target.exists():
            abort(404)
        return send_from_directory(output_dir, filename, as_attachment=True)

    @app.callback(Output("page", "children"), Input("location", "pathname"))
    def render_page(pathname: str | None):
        if pathname and pathname.startswith("/jobs/"):
            job_id = pathname.split("/jobs/", 1)[1].strip("/")
            return _job_layout(job_id)
        return _home_layout(store)

    @app.callback(
        Output("location", "pathname"),
        Input("start-report", "n_clicks"),
        State("business-prompt", "value"),
        prevent_initial_call=True,
    )
    def start_report(n_clicks, prompt):
        if not prompt or not prompt.strip():
            return no_update
        job_id = store.create_job(prompt.strip())
        EXECUTOR.submit(_run_job, job_id, prompt.strip(), store, service, reports)
        return f"/jobs/{job_id}"

    @app.callback(
        Output("job-status", "children"),
        Input("job-poll", "n_intervals"),
        State("location", "pathname"),
    )
    def refresh_job(n_intervals, pathname):
        if not pathname or not pathname.startswith("/jobs/"):
            return no_update
        job_id = pathname.split("/jobs/", 1)[1].strip("/")
        job = store.get_job(job_id)
        return _job_status(job_id, job)

    return app


def _run_job(job_id: str, prompt: str, store: JobStore, service: ResearchService, reports: ReportGenerator) -> None:
    def progress(percent: int, message: str) -> None:
        store.update_job(job_id, status="running", progress=percent, message=message)

    try:
        store.update_job(job_id, status="running", progress=2, message="Starting research")
        result = service.run(prompt, progress)
        exports = reports.export(job_id, result)
        result_payload = result.model_dump(mode="json")
        result_payload["exports"] = exports
        store.update_job(
            job_id,
            status="complete",
            progress=100,
            message="Report complete",
            result_json=result_payload,
            output_dir=exports["output_dir"],
        )
    except Exception as exc:
        store.update_job(job_id, status="error", progress=100, message="Report failed", error=str(exc))


def _home_layout(store: JobStore):
    recent = store.list_jobs(limit=8)
    return html.Main(
        [
            html.Section(
                [
                    html.Div(
                        [
                            html.H1("AI Business Starter"),
                            dcc.Textarea(
                                id="business-prompt",
                                placeholder="Example: I want to start a private-label insulated lunch box business in Toronto and sell online.",
                                className="prompt-input",
                            ),
                            html.Button("Generate Report", id="start-report", n_clicks=0, className="primary-button"),
                        ],
                        className="workspace",
                    )
                ],
                className="workband",
            ),
            html.Section(
                [
                    html.H2("Recent Reports"),
                    html.Div(
                        [
                            html.A(
                                [
                                    html.Span(job["status"], className=f"status {job['status']}"),
                                    html.Span(job["prompt"][:120]),
                                ],
                                href=f"/jobs/{job['id']}",
                                className="job-row",
                            )
                            for job in recent
                        ]
                        or [html.Div("No reports yet.", className="muted")],
                        className="job-list",
                    ),
                ],
                className="content-band",
            ),
        ]
    )


def _job_layout(job_id: str):
    return html.Main(
        [
            html.Nav([html.A("AI Business Starter", href="/"), html.Span(job_id[:8], className="muted")], className="topbar"),
            html.Section([html.Div(id="job-status", className="job-status")], className="content-band"),
        ]
    )


def _job_status(job_id: str, job: dict | None):
    if not job:
        return html.Div("Job not found.", className="error-panel")

    progress = job.get("progress", 0)
    status = job.get("status", "queued")
    result = job.get("result")
    children = [
        html.Div(
            [
                html.Div([html.Span(status, className=f"status {status}"), html.H1("Business Feasibility Report")], className="status-title"),
                html.P(job.get("prompt", ""), className="prompt-text"),
                html.Div(html.Div(style={"width": f"{progress}%"}), className="progress"),
                html.P(job.get("message", ""), className="muted"),
            ],
            className="summary-panel",
        )
    ]

    if status == "error":
        children.append(html.Div(job.get("error") or "Unknown error", className="error-panel"))
        return children

    if status != "complete" or not result:
        children.append(html.Div("Research is running. This page will refresh automatically.", className="muted"))
        return children

    scores = result.get("scores", {})
    brief = result.get("brief", {})
    exports = result.get("exports", {})
    children.extend(
        [
            html.Div(
                [
                    _metric("Verdict", scores.get("verdict", "")),
                    _metric("Opportunity", f"{scores.get('opportunity_score', 0)}/100"),
                    _metric("Demand", f"{scores.get('demand_score', 0)}/100"),
                    _metric("Sourcing", f"{scores.get('sourcing_score', 0)}/100"),
                ],
                className="metrics",
            ),
            html.Div(
                [
                    html.H2("Downloads"),
                    html.Div(
                        [
                            html.A("PDF", href=f"/download/{job_id}/report.pdf", className="download"),
                            html.A("HTML", href=f"/download/{job_id}/report.html", className="download"),
                            html.A("Markdown", href=f"/download/{job_id}/report.md", className="download"),
                            html.A("Competitors CSV", href=f"/download/{job_id}/competitors.csv", className="download"),
                            html.A("Product Competitors CSV", href=f"/download/{job_id}/product_competitors.csv", className="download"),
                            html.A("Suppliers CSV", href=f"/download/{job_id}/suppliers.csv", className="download"),
                            html.A("Leads CSV", href=f"/download/{job_id}/leads.csv", className="download"),
                            html.A("Locations CSV", href=f"/download/{job_id}/location_recommendations.csv", className="download"),
                        ],
                        className="downloads",
                    ),
                ],
                className="section",
            ),
            html.Div(
                [
                    html.H2("Conclusion"),
                    html.P(scores.get("rationale", "")),
                    html.H2("Detected Business"),
                    html.P(f"{brief.get('business_type', '').replace('_', ' ')} - {brief.get('city') or 'location not specified'}"),
                    html.H2("Competitor Directory"),
                    _competitor_directory_preview(result),
                    html.H2("Physical Store Location Strategy"),
                    _location_recommendations_preview(result.get("location_recommendations", [])),
                    html.H2("Top Product Competitors"),
                    _product_competitors_preview(result.get("product_competitors", [])),
                    html.H2("Top Suppliers"),
                    _suppliers_preview(result.get("suppliers", [])),
                    html.H2("Gaps"),
                    _gaps_preview(result.get("gaps", [])),
                    html.H2("Source Status"),
                    _status_preview(result.get("statuses", [])),
                ],
                className="section",
            ),
        ]
    )
    return children


def _metric(label: str, value: str):
    return html.Div([html.Span(label), html.Strong(value)], className="metric")


def _suppliers_preview(suppliers: list[dict]):
    if not suppliers:
        return html.P("No suppliers collected.", className="muted")
    return html.Table(
        [
            html.Thead(html.Tr([html.Th("Supplier"), html.Th("Platform"), html.Th("Score"), html.Th("Link")])),
            html.Tbody(
                [
                    html.Tr(
                        [
                            html.Td(item.get("name")),
                            html.Td(item.get("platform")),
                            html.Td(item.get("sourcing_score")),
                            html.Td(html.A("Open", href=item.get("url"), target="_blank") if item.get("url") else ""),
                        ]
                    )
                    for item in suppliers[:8]
                ]
            ),
        ]
    )


def _competitor_directory_preview(result: dict):
    competitors = result.get("competitors", []) or []
    products = result.get("product_competitors", []) or []
    rows = []
    for item in competitors[:8]:
        site = item.get("website") or item.get("domain")
        rows.append(
            {
                "name": item.get("name"),
                "site": _site_url(site),
                "type": "Business/local",
                "location": item.get("location") or ", ".join((item.get("selling_channels") or [])[:3]),
                "signal": _business_signal(item),
                "source": item.get("source"),
            }
        )
    for item in products[:8]:
        site = item.get("brand_site_url") or item.get("url")
        rows.append(
            {
                "name": item.get("brand") or item.get("name"),
                "site": _site_url(site),
                "type": "Product/brand",
                "location": ", ".join((item.get("selling_channels") or [])[:3]) or item.get("marketplace"),
                "signal": _product_signal(item),
                "source": item.get("source") or item.get("marketplace"),
            }
        )
    if not rows:
        return html.P("No competitor names and business sites collected yet.", className="muted")
    return html.Table(
        [
            html.Thead(html.Tr([html.Th("Competitor"), html.Th("Business Site"), html.Th("Type"), html.Th("Location / Channel"), html.Th("Signal"), html.Th("Source")])),
            html.Tbody(
                [
                    html.Tr(
                        [
                            html.Td(item["name"]),
                            html.Td(html.A(_display_site(item["site"]), href=item["site"], target="_blank") if item["site"] else ""),
                            html.Td(item["type"]),
                            html.Td(item["location"]),
                            html.Td(item["signal"]),
                            html.Td(item["source"]),
                        ]
                    )
                    for item in rows[:12]
                ]
            ),
        ]
    )


def _location_recommendations_preview(recommendations: list[dict]):
    if not recommendations:
        return html.P("No physical-store location recommendations generated.", className="muted")
    return html.Table(
        [
            html.Thead(html.Tr([html.Th("Area"), html.Th("Recommendation"), html.Th("Why"), html.Th("Competitors"), html.Th("Map")])),
            html.Tbody(
                [
                    html.Tr(
                        [
                            html.Td(item.get("area_name")),
                            html.Td(item.get("recommendation")),
                            html.Td(item.get("reason")),
                            html.Td(item.get("competitor_count") or ""),
                            html.Td(html.A("Open map", href=item.get("map_url"), target="_blank") if item.get("map_url") else ""),
                        ]
                    )
                    for item in recommendations[:6]
                ]
            ),
        ]
    )


def _product_competitors_preview(products: list[dict]):
    if not products:
        return html.P("No product competitors collected.", className="muted")
    return html.Table(
        [
            html.Thead(html.Tr([html.Th("Image"), html.Th("Product"), html.Th("Brand Site"), html.Th("Where Sold"), html.Th("Price"), html.Th("Est. Units/mo"), html.Th("Est. Revenue/mo"), html.Th("Link")])),
            html.Tbody(
                [
                    html.Tr(
                        [
                            html.Td(html.Img(src=item.get("image_url"), style={"width": "58px", "height": "58px", "objectFit": "contain"}) if item.get("image_url") else ""),
                            html.Td(item.get("name")),
                            html.Td(html.A("Site", href=item.get("brand_site_url"), target="_blank") if item.get("brand_site_url") else ""),
                            html.Td(", ".join((item.get("selling_channels") or [])[:3])),
                            html.Td(_money(item.get("price"))),
                            html.Td(item.get("estimated_monthly_units") or ""),
                            html.Td(_money(item.get("estimated_monthly_revenue"))),
                            html.Td(html.A("Open", href=item.get("url"), target="_blank") if item.get("url") else ""),
                        ]
                    )
                    for item in products[:8]
                ]
            ),
        ]
    )


def _gaps_preview(gaps: list[dict]):
    if not gaps:
        return html.P("No major gaps detected.", className="muted")
    return html.Ul([html.Li([html.Strong(item.get("title", "")), html.Span(f": {item.get('description', '')}")]) for item in gaps[:8]])


def _status_preview(statuses: list[dict]):
    return html.Table(
        [
            html.Thead(html.Tr([html.Th("Source"), html.Th("State"), html.Th("Records"), html.Th("Message")])),
            html.Tbody(
                [
                    html.Tr([html.Td(item.get("source")), html.Td(item.get("state")), html.Td(item.get("records")), html.Td(item.get("message"))])
                    for item in statuses
                ]
            ),
        ]
    )


def _money(value):
    if value is None or value == "":
        return ""


def _site_url(value):
    if not value:
        return None
    if str(value).startswith("http://") or str(value).startswith("https://"):
        return value
    return f"https://{value}"


def _display_site(value):
    if not value:
        return ""
    return str(value).replace("https://", "").replace("http://", "").split("/")[0]


def _business_signal(item: dict) -> str:
    pieces = []
    if item.get("estimated_ad_budget"):
        pieces.append(f"ad budget {_money(item.get('estimated_ad_budget'))}")
    if item.get("seo_monthly_clicks"):
        pieces.append(f"SEO {float(item.get('seo_monthly_clicks')):,.0f}/mo")
    if item.get("review_count"):
        pieces.append(f"{item.get('review_count')} reviews")
    if item.get("missing_website"):
        pieces.append("missing website")
    return "; ".join(pieces)


def _product_signal(item: dict) -> str:
    pieces = []
    if item.get("estimated_monthly_revenue"):
        pieces.append(f"revenue {_money(item.get('estimated_monthly_revenue'))}/mo")
    if item.get("estimated_monthly_units"):
        pieces.append(f"{item.get('estimated_monthly_units'):,} units/mo")
    if item.get("bsr"):
        pieces.append(f"BSR {item.get('bsr'):,}")
    if item.get("review_count"):
        pieces.append(f"{item.get('review_count'):,} reviews")
    return "; ".join(pieces)
    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return ""


def _index_string() -> str:
    return """<!DOCTYPE html>
<html>
  <head>
    {%metas%}
    <title>{%title%}</title>
    {%favicon%}
    {%css%}
    <style>
      body { margin: 0; font-family: Inter, Segoe UI, Arial, sans-serif; background: #f6f8fb; color: #1f2933; }
      .shell { min-height: 100vh; }
      .workband { padding: 40px 24px 28px; background: #ffffff; border-bottom: 1px solid #d9e2ec; }
      .content-band { max-width: 1120px; margin: 0 auto; padding: 28px 24px; }
      .workspace { max-width: 980px; margin: 0 auto; display: grid; gap: 16px; }
      h1 { font-size: 30px; margin: 0; letter-spacing: 0; }
      h2 { font-size: 18px; margin: 18px 0 10px; letter-spacing: 0; }
      .prompt-input { width: 100%; min-height: 180px; resize: vertical; border: 1px solid #bcccdc; border-radius: 8px; padding: 14px; font-size: 15px; box-sizing: border-box; background: #fbfdff; }
      .primary-button, .download { border: 0; border-radius: 8px; background: #0f6b5f; color: white; padding: 11px 16px; font-size: 14px; text-decoration: none; cursor: pointer; justify-self: start; }
      .download { display: inline-block; background: #315d9c; }
      .downloads { display: flex; gap: 10px; flex-wrap: wrap; }
      .job-list { display: grid; gap: 8px; }
      .job-row { display: grid; grid-template-columns: 96px 1fr; gap: 10px; align-items: center; padding: 12px 0; color: #1f2933; text-decoration: none; border-bottom: 1px solid #d9e2ec; }
      .topbar { height: 54px; display: flex; align-items: center; justify-content: space-between; padding: 0 24px; background: #ffffff; border-bottom: 1px solid #d9e2ec; }
      .topbar a { color: #0f6b5f; font-weight: 700; text-decoration: none; }
      .summary-panel, .section { background: #ffffff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 18px; margin-bottom: 16px; }
      .status-title { display: flex; gap: 12px; align-items: center; justify-content: space-between; flex-wrap: wrap; }
      .prompt-text { margin: 12px 0; color: #334e68; }
      .muted { color: #6b7c93; }
      .status { display: inline-block; border-radius: 999px; padding: 4px 9px; font-size: 12px; background: #d9e2ec; text-transform: capitalize; }
      .status.complete { background: #c6f6d5; color: #22543d; }
      .status.running, .status.queued { background: #bee3f8; color: #2a4365; }
      .status.error { background: #fed7d7; color: #742a2a; }
      .progress { height: 10px; background: #e6eef6; border-radius: 999px; overflow: hidden; }
      .progress div { height: 10px; background: #0f6b5f; }
      .metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-bottom: 16px; }
      .metric { background: #ffffff; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; display: grid; gap: 6px; }
      .metric span { color: #6b7c93; font-size: 13px; }
      .metric strong { font-size: 22px; }
      .error-panel { background: #fff5f5; border: 1px solid #feb2b2; color: #742a2a; padding: 14px; border-radius: 8px; }
      table { border-collapse: collapse; width: 100%; margin: 8px 0 16px; background: #ffffff; }
      th, td { border: 1px solid #d9e2ec; padding: 8px; text-align: left; vertical-align: top; font-size: 14px; }
      th { background: #f0f4f8; }
      @media (max-width: 720px) {
        .workband { padding: 24px 14px; }
        .content-band { padding: 18px 14px; }
        .job-row { grid-template-columns: 1fr; }
      }
    </style>
  </head>
  <body>
    {%app_entry%}
    <footer>{%config%}{%scripts%}{%renderer%}</footer>
  </body>
</html>"""
