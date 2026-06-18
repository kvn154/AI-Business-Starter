from ai_business_starter.core.parser import parse_business_prompt
from ai_business_starter.sources.product_marketplaces import _matches_product_tokens, _records_to_product_competitors, _specific_product_tokens


def test_records_to_product_competitors_estimates_sales_and_keeps_image():
    products = _records_to_product_competitors(
        [
            {
                "asin": "B001",
                "name": "Insulated Lunch Box",
                "product_url": "https://amazon.example/product",
                "image_url": "https://images.example/lunch.jpg",
                "price": "$24.99",
                "rating": "4.6 out of 5 stars",
                "num_reviews": "1.2K",
                "num_purchases": "500+ bought in past month",
                "sponsored": "Yes",
            }
        ]
    )

    assert products[0].image_url == "https://images.example/lunch.jpg"
    assert products[0].bought_past_month == 500
    assert products[0].estimated_monthly_units == 500
    assert products[0].estimated_monthly_revenue == 12495
    assert products[0].ad_signal == "Sponsored listing observed"


def test_cached_marketplace_matching_uses_specific_product_tokens():
    brief = parse_business_prompt("Start a private label insulated lunch box brand on Amazon")
    tokens = _specific_product_tokens(brief, ["insulated lunch box best seller high review BSR"])

    assert {"insulated", "lunch", "box"}.issubset(set(tokens))
    assert _matches_product_tokens("large insulated lunch box for kids", tokens)
    assert not _matches_product_tokens("drawer labels and office organizers", tokens)
