from ai_business_starter.analysis.scoring import estimate_landed_cost, estimate_margin, score_supplier
from ai_business_starter.core.models import SupplierCandidate


def test_supplier_score_rewards_manufacturer_fit():
    supplier = SupplierCandidate(
        name="Test Factory",
        platform="Alibaba",
        url="https://example.com",
        manufacturer_type="manufacturer",
        oem_odm=True,
        moq=100,
        sample_available=True,
        unit_price_min=4.0,
        certifications=["ISO 9001"],
        years_active=5,
        rating=4.7,
        buyer_protection=True,
    )

    scored = score_supplier(supplier, desired_quantity=500, expected_price=20)

    assert scored.sourcing_score >= 80


def test_margin_estimates():
    landed = estimate_landed_cost(10)

    assert landed == 15.5
    assert estimate_margin(50, landed) == 69.0
