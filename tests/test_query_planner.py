from ai_business_starter.core.parser import parse_business_prompt
from ai_business_starter.core.query_planner import fallback_query_plan, generate_query_plan
from ai_business_starter.core.config import Settings


def test_fallback_query_plan_asks_for_specific_competitor_and_sales_queries():
    brief = parse_business_prompt("Start a private label insulated lunch box brand for Amazon")

    plan = fallback_query_plan(brief)
    google_queries = [item.query for item in plan.google_queries]
    amazon_queries = [item.query for item in plan.amazon_queries]
    sourcing_queries = [item.query for item in plan.sourcing_queries]

    assert any("competitors names official websites" in query for query in google_queries)
    assert any("where do" in query and "brands sell" in query for query in google_queries)
    assert any("BSR" in query for query in amazon_queries)
    assert any("MOQ" in query or "unit price" in query for query in sourcing_queries)
    assert plan.generated_by == "heuristic"


def test_generate_query_plan_prunes_product_workflows_for_online_service():
    brief = parse_business_prompt("Launch an AI bookkeeping automation service for small ecommerce stores")

    plan = generate_query_plan(brief, Settings(gemini_api_key=""))

    assert plan.google_queries
    assert plan.amazon_queries == []
    assert plan.sourcing_queries == []
    assert plan.maps_queries == []
