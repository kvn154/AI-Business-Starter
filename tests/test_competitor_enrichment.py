from ai_business_starter.core.config import Settings
from ai_business_starter.core.models import CompetitorProfile, ProductCompetitor
from ai_business_starter.sources.competitor_enrichment import CompetitorEnrichmentSource


def test_competitor_enrichment_generates_manual_queries_when_selenium_disabled():
    source = CompetitorEnrichmentSource(Settings(enable_google_selenium=False))

    payload = source.enrich(
        [CompetitorProfile(name="Acme Coffee")],
        [ProductCompetitor(name="Hydro Bottle", brand="Hydro")],
    )

    queries = [item.data["query"] for item in payload.evidence]
    assert "when did Acme Coffee start founded" in queries
    assert "where does Hydro sell buy retailers" in queries
    assert payload.status.state.value == "partial"
