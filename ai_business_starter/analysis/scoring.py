from __future__ import annotations

from statistics import mean

from ai_business_starter.core.models import (
    Confidence,
    Estimate,
    MarketGap,
    MetricExplanation,
    ProductSourcingOption,
    ReportScores,
    ResearchResult,
    SupplierCandidate,
)


def score_supplier(candidate: SupplierCandidate, desired_quantity: int | None = None, expected_price: float | None = None) -> SupplierCandidate:
    score = 35.0

    if candidate.manufacturer_type == "manufacturer":
        score += 12
    elif candidate.manufacturer_type == "trader":
        score -= 5

    if candidate.oem_odm:
        score += 10
    if candidate.sample_available:
        score += 8
    if candidate.buyer_protection:
        score += 8
    if candidate.certifications:
        score += min(10, len(candidate.certifications) * 3)
    if candidate.years_active:
        score += min(10, candidate.years_active * 1.5)
    if candidate.rating:
        score += max(0, min(10, (candidate.rating - 3.5) * 6))

    if candidate.moq and desired_quantity:
        if candidate.moq <= desired_quantity:
            score += 10
        elif candidate.moq <= desired_quantity * 2:
            score += 3
        else:
            score -= 10
    elif candidate.moq and candidate.moq <= 100:
        score += 4

    if candidate.unit_price_min and expected_price:
        margin_proxy = (expected_price - candidate.unit_price_min) / expected_price
        if margin_proxy >= 0.6:
            score += 10
        elif margin_proxy >= 0.4:
            score += 5
        elif margin_proxy < 0.2:
            score -= 8

    candidate.trust_score = round(max(0, min(100, score)), 1)
    candidate.sourcing_score = candidate.trust_score
    return candidate


def estimate_landed_cost(unit_price: float | None) -> float | None:
    if unit_price is None:
        return None
    # Conservative placeholder for freight, payment, duty, inspection, and waste.
    return round(unit_price * 1.55, 2)


def estimate_margin(retail_price: float | None, landed_cost: float | None) -> float | None:
    if not retail_price or not landed_cost or retail_price <= 0:
        return None
    return round(((retail_price - landed_cost) / retail_price) * 100, 1)


def build_sourcing_options(suppliers: list[SupplierCandidate], expected_retail_price: float | None = None) -> list[ProductSourcingOption]:
    options: list[ProductSourcingOption] = []
    for supplier in sorted(suppliers, key=lambda item: item.sourcing_score, reverse=True)[:8]:
        unit = supplier.unit_price_min or supplier.unit_price_max
        landed = estimate_landed_cost(unit)
        options.append(
            ProductSourcingOption(
                supplier_name=supplier.name,
                platform=supplier.platform,
                product_url=supplier.url,
                estimated_unit_cost=unit,
                estimated_landed_cost=landed,
                estimated_gross_margin_percent=estimate_margin(expected_retail_price, landed),
                margin_notes="Landed cost estimate uses a 1.55x factor for freight, duty, payment fees, inspection, and spoilage.",
                confidence=Confidence.LOW if unit is None else Confidence.MEDIUM,
            )
        )
    return options


def score_research_result(result: ResearchResult) -> ResearchResult:
    demand_score = _demand_score(result)
    competition_score = _competition_score(result)
    sourcing_score = _sourcing_score(result)
    gap_score = min(100, len(result.gaps) * 18 + len(result.leads) * 4)

    weights = {
        "demand": 0.34,
        "competition": 0.24,
        "sourcing": 0.22 if result.brief.is_product else 0.08,
        "gap": 0.20,
    }
    total_weight = sum(weights.values())
    opportunity = (
        demand_score * weights["demand"]
        + competition_score * weights["competition"]
        + sourcing_score * weights["sourcing"]
        + gap_score * weights["gap"]
    ) / total_weight

    verdict, rationale = _verdict(opportunity, result)
    result.scores = ReportScores(
        opportunity_score=round(opportunity, 1),
        demand_score=round(demand_score, 1),
        competition_score=round(competition_score, 1),
        sourcing_score=round(sourcing_score, 1),
        gap_score=round(gap_score, 1),
        verdict=verdict,
        rationale=rationale,
    )
    result.metric_explanations = _metric_explanations(result, weights, total_weight)
    result.estimates.extend(_core_estimates(result))
    return result


def _demand_score(result: ResearchResult) -> float:
    score = 35 + min(25, len(result.evidence) * 3)
    spyfu_signal = sum(1 for item in result.evidence if "SpyFu" in item.source_name)
    score += min(20, spyfu_signal * 5)
    if result.competitors:
        score += min(15, len(result.competitors) * 2)
    if result.product_competitors:
        score += min(20, len(result.product_competitors) * 2)
        scored_products = [item for item in result.product_competitors if item.estimated_monthly_units]
        score += min(15, len(scored_products) * 3)
    if result.suppliers:
        score += 5
    return max(0, min(100, score))


def _competition_score(result: ResearchResult) -> float:
    if not result.competitors:
        competitor_count = len(result.product_competitors)
        if not competitor_count:
            return 55
        return max(20, min(78, 70 - competitor_count * 2.5))
    competitor_count = len(result.competitors) + len(result.product_competitors)
    avg_reviews = mean([c.review_count for c in result.competitors if c.review_count is not None] or [0])
    missing_site_count = sum(1 for c in result.competitors if c.missing_website)
    score = 72 - min(35, competitor_count * 2.5) - min(18, avg_reviews / 80)
    score += min(22, missing_site_count * 5)
    return max(0, min(100, score))


def _sourcing_score(result: ResearchResult) -> float:
    if not result.brief.is_product:
        return 60
    if not result.suppliers:
        return 25
    return mean([supplier.sourcing_score for supplier in result.suppliers])


def _verdict(score: float, result: ResearchResult) -> tuple[str, str]:
    if score >= 72:
        return "Go", "The evidence shows demand, reachable gaps, and manageable execution risk."
    if score >= 55:
        return "Go with caution", "The idea has promise, but the report found enough risk to validate with small tests first."
    if score >= 42:
        return "Niche down or wait", "The opportunity needs sharper positioning, better sourcing, or a less crowded entry point."
    return "No-go for now", "The current evidence does not support launching without major changes."


def _core_estimates(result: ResearchResult) -> list[Estimate]:
    estimates = [
        Estimate(
            name="Opportunity score",
            value=f"{result.scores.opportunity_score}/100",
            method="Weighted score from demand, competition, sourcing, and gap signals.",
            confidence=Confidence.MEDIUM,
        )
    ]
    if result.suppliers:
        best = max(result.suppliers, key=lambda supplier: supplier.sourcing_score)
        estimates.append(
            Estimate(
                name="Best supplier fit",
                value=f"{best.name} ({best.sourcing_score}/100)",
                method="Supplier score from MOQ, manufacturer signal, OEM/ODM, buyer protection, certifications, price, and trust fields.",
                confidence=Confidence.MEDIUM,
            )
        )
    return estimates


def _metric_explanations(result: ResearchResult, weights: dict[str, float], total_weight: float) -> list[MetricExplanation]:
    sources = _source_names(result)
    weighted_method = (
        f"Weighted blend: demand {weights['demand'] / total_weight:.0%}, "
        f"competition {weights['competition'] / total_weight:.0%}, "
        f"sourcing {weights['sourcing'] / total_weight:.0%}, "
        f"gaps {weights['gap'] / total_weight:.0%}."
    )
    return [
        MetricExplanation(
            metric="opportunity_score",
            label="Opportunity score",
            score=result.scores.opportunity_score,
            meaning="Overall attractiveness of starting this business from 0-100. Higher means the evidence points to better launch potential.",
            method=f"{weighted_method} It combines demand evidence, competitive pressure, sourcing feasibility, and identified openings.",
            evidence_sources=sources,
        ),
        MetricExplanation(
            metric="demand_score",
            label="Demand score",
            score=result.scores.demand_score,
            meaning="How much evidence points to real buyer interest, search activity, marketplace activity, or existing sales.",
            method="Starts at a baseline, then adds evidence volume, SpyFu signals, local or online competitors, Amazon competitors, usable BSR/bought-past-month sales indicators, and supplier presence.",
            evidence_sources=_matching_sources(result, ["Media Search", "SpyFu", "Google Places", "Product Marketplaces", "Helium 10", "Manufacturer Sourcing"]),
        ),
        MetricExplanation(
            metric="competition_score",
            label="Competition score",
            score=result.scores.competition_score,
            meaning="How manageable the competitive landscape looks. Higher means competition appears less dangerous or has exploitable weaknesses.",
            method="Penalizes higher competitor counts and stronger review density; rewards local competitors that appear to lack websites or clear digital presence.",
            evidence_sources=_matching_sources(result, ["Google Places", "Product Marketplaces", "Competitor Enrichment", "SpyFu"]),
        ),
        MetricExplanation(
            metric="sourcing_score",
            label="Sourcing score",
            score=result.scores.sourcing_score,
            meaning="How feasible it appears to source, manufacture, customize, or private-label the product or deliver the offer.",
            method="For products, averages supplier scores based on MOQ fit, manufacturer/trader signal, OEM/ODM, samples, buyer protection, certifications, years active, rating, price, and margin proxy. Non-products use a neutral feasibility baseline.",
            evidence_sources=_matching_sources(result, ["Manufacturer Sourcing", "Product Marketplaces"]),
        ),
        MetricExplanation(
            metric="gap_score",
            label="Gap score",
            score=result.scores.gap_score,
            meaning="How many actionable openings the system found, such as weak websites, poor reviews, unmet needs, sourcing angle, or lead opportunities.",
            method="Adds points for detected gaps and leads, capped at 100. Gaps come from competitor weaknesses, negative-review themes, missing-web presence, and source evidence.",
            evidence_sources=_matching_sources(result, ["Media Search", "Google Places", "Competitor Enrichment", "Product Marketplaces"]),
        ),
    ]


def _source_names(result: ResearchResult) -> list[str]:
    usable_status_sources = {status.source for status in result.statuses if status.state.value not in {"skipped", "error"}}
    names = sorted({item.source_name for item in result.evidence} | usable_status_sources)
    return names or ["No evidence sources recorded"]


def _matching_sources(result: ResearchResult, names: list[str]) -> list[str]:
    available = _source_names(result)
    matched = [source for source in available if any(name in source for name in names)]
    return matched or available
