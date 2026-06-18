from pathlib import Path

from ai_business_starter.core.models import BusinessBrief, BusinessType, CompetitorProfile, MetricExplanation, QuerySpec, ResearchQueryPlan, ResearchResult, SupplierCandidate
from ai_business_starter.reports.generator import ReportGenerator, render_markdown


def test_report_render_and_exports(tmp_path: Path):
    brief = BusinessBrief(raw_prompt="start a lunch box brand", idea="lunch box brand", business_type=BusinessType.ECOMMERCE_PRODUCT, is_product=True)
    result = ResearchResult(
        brief=brief,
        query_plan=ResearchQueryPlan(
            google_queries=[QuerySpec(target="google", query="top lunch box competitors official websites", purpose="Find competitors", priority=10)],
            amazon_queries=[QuerySpec(target="amazon", query="lunch box best seller BSR", purpose="Find product sales signals", priority=9)],
        ),
        competitors=[CompetitorProfile(name="Competitor", website="https://competitor.example", source="fixture", missing_website=True)],
        suppliers=[SupplierCandidate(name="Factory", platform="Alibaba", url="https://example.com", sourcing_score=81)],
        metric_explanations=[
            MetricExplanation(
                metric="opportunity_score",
                label="Opportunity score",
                score=72,
                meaning="Overall attractiveness.",
                method="Weighted blend.",
                evidence_sources=["Fixture"],
            )
        ],
        rfq_draft="Subject: RFQ",
    )

    markdown = render_markdown(result)
    exports = ReportGenerator(tmp_path).export("job1", result)

    assert "AI Business Starter Report" in markdown
    assert "## AI Query Plan" in markdown
    assert "## Score Labels And Methodology" in markdown
    assert "## Competitor Directory" in markdown
    assert "competitor.example" in markdown
    assert Path(exports["markdown"]).exists()
    assert Path(exports["html"]).exists()
    assert Path(exports["suppliers_csv"]).exists()
    assert Path(exports["location_recommendations_csv"]).exists()
