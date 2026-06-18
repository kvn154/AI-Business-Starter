from pathlib import Path

from ai_business_starter.core.config import Settings
from ai_business_starter.core.research import ResearchService
from ai_business_starter.sources.sourcing import ManufacturerSourcingSource


def test_research_service_degrades_without_keys(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(ManufacturerSourcingSource, "_parse_first_static_matches", lambda self, url, platform, query: [])
    settings = Settings(database_path=tmp_path / "jobs.sqlite3", output_dir=tmp_path / "out", enable_google_selenium=False)
    service = ResearchService(settings)

    result = service.run("I want to manufacture a custom water bottle and sell it online")

    assert result.suppliers
    assert result.rfq_draft.startswith("Subject: RFQ")
    assert result.query_plan is not None
    assert result.query_plan.google_queries
    assert result.metric_explanations
    assert any(status.source == "SpyFu" and status.state.value == "skipped" for status in result.statuses)
    assert result.scores.opportunity_score > 0
