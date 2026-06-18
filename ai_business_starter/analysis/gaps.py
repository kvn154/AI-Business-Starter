from __future__ import annotations

from ai_business_starter.core.models import CompetitorProfile, Confidence, Lead, MarketGap, ResearchResult


NEGATIVE_THEME_WORDS = {
    "slow service": ["slow", "wait", "late", "delay"],
    "bad website or booking": ["website", "booking", "online", "reservation"],
    "price complaints": ["expensive", "overpriced", "price"],
    "quality complaints": ["quality", "broken", "poor", "cheap"],
    "delivery or shipping": ["delivery", "shipping", "lost", "damaged"],
    "customer service": ["rude", "support", "service", "refund"],
}


def detect_gaps(result: ResearchResult) -> ResearchResult:
    result.gaps.extend(_website_gaps(result.competitors))
    result.gaps.extend(_review_theme_gaps(result.competitors))
    result.gaps.extend(_sourcing_gaps(result))
    result.leads.extend(_lead_candidates(result))
    return result


def _website_gaps(competitors: list[CompetitorProfile]) -> list[MarketGap]:
    if not competitors:
        return []
    missing = [competitor for competitor in competitors if competitor.missing_website]
    if len(missing) < max(1, len(competitors) // 3):
        return []
    return [
        MarketGap(
            title="Competitors with weak web presence",
            description=f"{len(missing)} of {len(competitors)} visible competitors appear to lack a website. A clean website, ordering/contact flow, and SEO pages could be a real opening.",
            source="Google Places",
            confidence=Confidence.MEDIUM,
            evidence_urls=[url for competitor in missing for url in competitor.evidence_urls[:1]],
        )
    ]


def _review_theme_gaps(competitors: list[CompetitorProfile]) -> list[MarketGap]:
    gaps: list[MarketGap] = []
    theme_counts: dict[str, int] = {}
    for competitor in competitors:
        for theme in competitor.negative_review_themes:
            theme_counts[theme] = theme_counts.get(theme, 0) + 1
    for theme, count in sorted(theme_counts.items(), key=lambda item: item[1], reverse=True):
        if count >= 2:
            gaps.append(
                MarketGap(
                    title=f"Review gap: {theme}",
                    description=f"Multiple competitors show complaints around {theme}. Positioning against this pain point could help the launch.",
                    source="Reviews",
                    confidence=Confidence.MEDIUM,
                )
            )
    return gaps


def _sourcing_gaps(result: ResearchResult) -> list[MarketGap]:
    if not result.brief.is_product:
        return []
    if not result.suppliers:
        return [
            MarketGap(
                title="Supplier validation needed",
                description="No supplier candidates were found. The product needs manual sourcing validation before committing.",
                source="Manufacturer Sourcing",
                confidence=Confidence.LOW,
            )
        ]
    high_moq = [supplier for supplier in result.suppliers if supplier.moq and supplier.moq > (result.brief.desired_quantity or 100)]
    if high_moq:
        return [
            MarketGap(
                title="MOQ risk",
                description="Some suppliers may require more units than a lean first order. Ask for samples and lower MOQ pilot orders.",
                source="Manufacturer Sourcing",
                confidence=Confidence.MEDIUM,
                evidence_urls=[supplier.url for supplier in high_moq[:5]],
            )
        ]
    return []


def _lead_candidates(result: ResearchResult) -> list[Lead]:
    leads: list[Lead] = []
    for competitor in result.competitors:
        if competitor.missing_website:
            leads.append(
                Lead(
                    name=competitor.name,
                    lead_type="weak_competitor_web_presence",
                    contact_url=competitor.evidence_urls[0] if competitor.evidence_urls else competitor.website,
                    reason="Competitor appears to lack a website; useful for differentiation or B2B outreach.",
                    score=65,
                    confidence=Confidence.MEDIUM,
                )
            )
    for supplier in result.suppliers[:8]:
        leads.append(
            Lead(
                name=supplier.name,
                lead_type="supplier",
                contact_url=supplier.url,
                reason=f"Potential manufacturer or sourcing lead from {supplier.platform}.",
                score=supplier.sourcing_score,
                confidence=Confidence.MEDIUM,
            )
        )
    return leads
