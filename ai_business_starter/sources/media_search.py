from __future__ import annotations

from ai_business_starter.core.config import Settings
from urllib.parse import urlparse

from ai_business_starter.core.models import BusinessBrief, CompetitorProfile, Confidence, EvidenceItem, Lead, ResearchQueryPlan, SourceState, SourceStatus
from ai_business_starter.sources.base import SourcePayload
from ai_business_starter.sources.google_search import GoogleSearchClient


class MediaSearchSource:
    name = "Media Search"

    def __init__(self, settings: Settings):
        self.settings = settings

    def collect(self, brief: BusinessBrief, query_plan: ResearchQueryPlan | None = None) -> SourcePayload:
        queries = _queries(brief, query_plan)
        evidence: list[EvidenceItem] = []
        leads: list[Lead] = []
        competitors: list[CompetitorProfile] = []
        warnings: list[str] = []
        search_client = GoogleSearchClient(self.settings)

        if self.settings.enable_google_selenium:
            try:
                for query in queries[:4]:
                    for item in search_client.search(query):
                        title = item.get("title", "Search result")
                        url = item.get("url")
                        snippet = item.get("snippet", "")
                        evidence.append(
                            EvidenceItem(
                                source_name=self.name,
                                title=title,
                                url=url,
                                summary=snippet,
                                confidence=Confidence.MEDIUM,
                                data={"query": query, "provider": "selenium_google"},
                            )
                        )
                        if url:
                            leads.append(Lead(name=title[:90], lead_type="web_result", contact_url=url, reason=f"Found for query: {query}", score=45))
                            competitor = _competitor_from_result(title, url, snippet, query)
                            if competitor:
                                competitors.append(competitor)
            except Exception as exc:
                warnings.append(f"Selenium Google search failed: {exc}")
                evidence.extend(_manual_search_evidence(queries, search_client, "Selenium Google search was unavailable."))
        else:
            evidence.extend(_manual_search_evidence(queries, search_client, "Selenium Google search is disabled."))

        state = SourceState.READY if leads else SourceState.PARTIAL
        message = "Collected Google search results with Selenium." if leads else "Generated manual search URLs because Selenium search did not return live results."
        return SourcePayload(
            status=SourceStatus(source=self.name, state=state, message=message, records=len(evidence)),
            evidence=evidence,
            leads=leads,
            competitors=_dedupe_competitors(competitors),
            warnings=warnings,
        )


def _manual_search_evidence(queries: list[str], search_client: GoogleSearchClient, reason: str) -> list[EvidenceItem]:
    evidence: list[EvidenceItem] = []
    for query in queries:
        url = search_client.manual_url(query)
        evidence.append(
            EvidenceItem(
                source_name="Media Search",
                title=f"Manual search lead: {query}",
                url=url,
                summary=f"{reason} This generated Google search URL can be used for manual verification.",
                confidence=Confidence.LOW,
                data={"query": query, "provider": "manual_google_url"},
            )
        )
    return evidence


def _queries(brief: BusinessBrief, query_plan: ResearchQueryPlan | None = None) -> list[str]:
    if query_plan and query_plan.google_queries:
        return [item.query for item in sorted(query_plan.google_queries, key=lambda spec: spec.priority, reverse=True)]
    location = f" {brief.city}" if brief.city else ""
    base = brief.competitor_terms[0] if brief.competitor_terms else brief.idea
    return [
        f"{base}{location} competitors",
        f"{base} industry report market size",
        f"{base} customer complaints negative reviews",
        f"{base} suppliers manufacturers",
        f"{base} marketing strategy SEO PPC",
    ]


def _competitor_from_result(title: str, url: str | None, snippet: str, query: str) -> CompetitorProfile | None:
    if not url or not _is_competitor_query(query):
        return None
    domain = _domain(url)
    if not domain or _is_directory_or_media(domain):
        return None
    name = _clean_title(title, domain)
    return CompetitorProfile(
        name=name,
        domain=domain,
        website=url,
        source="Media Search",
        confidence=Confidence.LOW,
        evidence_urls=[url],
        founded_summary=snippet[:500],
    )


def _is_competitor_query(query: str) -> bool:
    lower = query.lower()
    return any(term in lower for term in ["competitor", "top ", "best ", "brands", "official websites", "where do", "where does"])


def _is_directory_or_media(domain: str) -> bool:
    blocked = [
        "google.",
        "yelp.",
        "tripadvisor.",
        "reddit.",
        "youtube.",
        "facebook.",
        "instagram.",
        "linkedin.",
        "tiktok.",
        "forbes.",
        "businessinsider.",
        "wikipedia.",
        "amazon.",
        "walmart.",
        "target.",
        "etsy.",
        "ebay.",
        "alibaba.",
        "globalsources.",
        "made-in-china.",
        "thomasnet.",
    ]
    return any(item in domain for item in blocked)


def _clean_title(title: str, domain: str) -> str:
    clean = title.split("|")[0].split(" - ")[0].strip()
    if not clean or len(clean) < 3:
        return domain
    return clean[:120]


def _domain(url: str) -> str:
    parsed = urlparse(url)
    domain = parsed.netloc.lower()
    if domain.startswith("www."):
        domain = domain[4:]
    return domain


def _dedupe_competitors(competitors: list[CompetitorProfile]) -> list[CompetitorProfile]:
    seen: set[str] = set()
    deduped: list[CompetitorProfile] = []
    for competitor in competitors:
        key = (competitor.domain or competitor.website or competitor.name).lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(competitor)
    return deduped[:20]
