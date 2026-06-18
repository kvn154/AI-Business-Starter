from ai_business_starter.analysis.location_strategy import build_location_strategy
from ai_business_starter.core.models import BusinessBrief, BusinessType, CompetitorProfile, ResearchResult


def test_location_strategy_groups_local_competitors_and_creates_map_links():
    brief = BusinessBrief(
        raw_prompt="open a coffee shop in Toronto",
        idea="open a coffee shop in Toronto",
        business_type=BusinessType.PHYSICAL_STORE,
        city="Toronto",
        is_physical=True,
        competitor_terms=["coffee shop"],
    )
    result = ResearchResult(
        brief=brief,
        competitors=[
            CompetitorProfile(name="Cafe A", location="123 Queen St W, Downtown, Toronto, ON", rating=3.8, missing_website=True, source="Google Places"),
            CompetitorProfile(name="Cafe B", location="200 Queen St W, Downtown, Toronto, ON", rating=4.0, missing_website=True, source="Google Places"),
            CompetitorProfile(name="Cafe C", location="10 King St E, Financial District, Toronto, ON", rating=4.7, source="Google Places"),
        ],
    )

    updated = build_location_strategy(result)

    assert updated.location_recommendations
    assert any("Downtown" in item.area_name for item in updated.location_recommendations)
    assert all(item.map_url and item.map_url.startswith("https://www.google.com/maps/search/") for item in updated.location_recommendations)
    assert any(item.source_name == "Location Strategy" for item in updated.evidence)


def test_location_strategy_generates_manual_checks_without_places_data():
    brief = BusinessBrief(
        raw_prompt="open a hair salon in Miami",
        idea="open a hair salon in Miami",
        business_type=BusinessType.PHYSICAL_STORE,
        city="Miami",
        is_physical=True,
        competitor_terms=["hair salon"],
    )
    result = build_location_strategy(ResearchResult(brief=brief))

    assert len(result.location_recommendations) >= 2
    assert result.location_recommendations[0].area_name == "Miami"
