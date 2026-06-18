from __future__ import annotations

from collections.abc import Callable

from ai_business_starter.analysis.gaps import detect_gaps
from ai_business_starter.analysis.location_strategy import build_location_strategy
from ai_business_starter.analysis.scoring import build_sourcing_options, score_research_result
from ai_business_starter.core.config import Settings
from ai_business_starter.core.models import CompetitorProfile, Confidence, EvidenceItem, ResearchResult
from ai_business_starter.core.parser import parse_business_prompt
from ai_business_starter.core.query_planner import generate_query_plan
from ai_business_starter.sources.competitor_enrichment import CompetitorEnrichmentSource
from ai_business_starter.sources.google_places import GooglePlacesSource
from ai_business_starter.sources.helium10 import Helium10BsrSource
from ai_business_starter.sources.media_search import MediaSearchSource
from ai_business_starter.sources.product_marketplaces import ProductMarketplaceSource
from ai_business_starter.sources.sourcing import ManufacturerSourcingSource, build_rfq_draft
from ai_business_starter.sources.spyfu import SpyFuSource


ProgressCallback = Callable[[int, str], None]


class ResearchService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def run(self, prompt: str, progress: ProgressCallback | None = None) -> ResearchResult:
        progress = progress or (lambda percent, message: None)
        progress(5, "Parsing business prompt")
        brief = parse_business_prompt(prompt)
        result = ResearchResult(brief=brief)

        progress(10, "Planning AI-selected research queries")
        query_plan = generate_query_plan(brief, self.settings)
        result.query_plan = query_plan
        result.evidence.append(_query_plan_evidence(query_plan))

        progress(18, "Searching media and industry evidence")
        self._merge(result, MediaSearchSource(self.settings).collect(brief, query_plan=query_plan))

        progress(32, "Checking local competitors")
        self._merge(result, GooglePlacesSource(self.settings).collect(brief, query_plan=query_plan))

        progress(46, "Checking product marketplaces")
        self._merge(result, ProductMarketplaceSource(self.settings).collect(brief, query_plan=query_plan))

        progress(55, "Estimating Amazon competitor sales from BSR and sales signals")
        self._merge(result, Helium10BsrSource(self.settings).collect(result.product_competitors))

        progress(63, "Enriching top competitors with site, started date, and selling channels")
        self._merge(result, CompetitorEnrichmentSource(self.settings).enrich(result.competitors, result.product_competitors, query_plan=query_plan))

        progress(70, "Finding physical product manufacturers")
        self._merge(result, ManufacturerSourcingSource(self.settings).collect(brief, query_plan=query_plan))

        progress(80, "Collecting SpyFu SEO/PPC signals")
        domains = _domains(result.competitors, result.product_competitors)
        self._merge(result, SpyFuSource(self.settings).collect(domains, country_code=brief.country))

        progress(84, "Detecting gaps and leads")
        result.competitors = _dedupe_competitors(result.competitors)
        result.rfq_draft = build_rfq_draft(brief, result.suppliers) if brief.is_product else ""
        result = build_location_strategy(result)
        result = detect_gaps(result)
        result.sourcing_options = build_sourcing_options(result.suppliers)

        progress(92, "Scoring opportunity")
        result = score_research_result(result)
        progress(100, "Research complete")
        return result

    def _merge(self, result: ResearchResult, payload) -> None:
        result.statuses.append(payload.status)
        result.evidence.extend(payload.evidence)
        result.competitors.extend(payload.competitors)
        result.product_competitors.extend(payload.product_competitors)
        result.suppliers.extend(payload.suppliers)
        result.leads.extend(payload.leads)
        result.warnings.extend(payload.warnings)


def _domains(competitors: list[CompetitorProfile], product_competitors=None) -> list[str]:
    domains: list[str] = []
    for competitor in competitors:
        domain = competitor.domain
        if domain and domain not in domains:
            domains.append(domain)
    for product in product_competitors or []:
        domain = _domain_from_url(product.brand_site_url)
        if domain and domain not in domains:
            domains.append(domain)
    return domains


def _dedupe_competitors(competitors: list[CompetitorProfile]) -> list[CompetitorProfile]:
    seen: set[str] = set()
    deduped: list[CompetitorProfile] = []
    for competitor in competitors:
        key = (competitor.domain or competitor.name).lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(competitor)
    return deduped


def _query_plan_evidence(query_plan) -> EvidenceItem:
    counts = {
        "google": len(query_plan.google_queries),
        "amazon": len(query_plan.amazon_queries),
        "sourcing": len(query_plan.sourcing_queries),
        "spyfu": len(query_plan.spyfu_queries),
        "maps": len(query_plan.maps_queries),
        "competitor_enrichment": len(query_plan.competitor_enrichment_queries),
    }
    total = sum(counts.values())
    return EvidenceItem(
        source_name="AI Query Planner",
        title="AI-selected research queries",
        summary=f"Generated {total} search prompts across Google, Amazon, sourcing, SpyFu, Maps, and competitor enrichment workflows.",
        confidence=Confidence.MEDIUM if query_plan.generated_by == "gemini" else Confidence.LOW,
        data={"generated_by": query_plan.generated_by, "counts": counts, "assumptions": query_plan.assumptions},
    )


def _domain_from_url(url: str | None) -> str | None:
    if not url:
        return None
    from urllib.parse import urlparse

    parsed = urlparse(url)
    domain = parsed.netloc.lower()
    if domain.startswith("www."):
        domain = domain[4:]
    return domain or None
