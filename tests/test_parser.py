from ai_business_starter.core.models import BusinessType
from ai_business_starter.core.parser import parse_business_prompt


def test_parse_physical_product_prompt():
    brief = parse_business_prompt("I want to start a private label lunch box shop in Toronto with 500 units")

    assert brief.city == "Toronto"
    assert brief.business_type == BusinessType.HYBRID
    assert brief.is_product is True
    assert brief.is_physical is True
    assert brief.desired_quantity == 500
    assert brief.product_keywords


def test_parse_online_service_prompt():
    brief = parse_business_prompt("Start an AI consulting agency for dentists")

    assert brief.business_type == BusinessType.ONLINE_SERVICE
    assert brief.is_service is True
    assert "consulting" in brief.competitor_terms[0]


def test_ecommerce_customer_service_prompt_is_not_physical_product():
    brief = parse_business_prompt("Launch an AI bookkeeping automation service for small ecommerce stores")

    assert brief.business_type == BusinessType.ONLINE_SERVICE
    assert brief.is_service is True
    assert brief.is_product is False
    assert brief.product_keywords == []
