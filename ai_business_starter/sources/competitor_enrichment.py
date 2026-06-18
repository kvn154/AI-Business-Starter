from __future__ import annotations

import re
from urllib.parse import urlparse

from ai_business_starter.core.config import Settings
from ai_business_starter.core.models import CompetitorProfile, Confidence, EvidenceItem, ProductCompetitor, ResearchQueryPlan, SourceState, SourceStatus
from ai_business_starter.sources.base import SourcePayload
from ai_business_starter.sources.google_search import GoogleSearchClient


class CompetitorEnrichmentSource:
    name = "Competitor Enrichment"

    def __init__(self, settings: Settings):
        self.settings = settings
        self.search_client = GoogleSearchClient(settings)

    def enrich(
        self,
        competitors: list[CompetitorProfile],
        product_competitors: list[ProductCompetitor],
        query_plan: ResearchQueryPlan | None = None,
    ) -> SourcePayload:
        evidence: list[EvidenceItem] = []
        warnings: list[str] = []
        enriched = 0

        limit = max(1, self.settings.google_enrichment_limit)
        targets = competitors[:limit]
        product_targets = _top_product_brands(product_competitors, limit=limit)
        query_templates = _enrichment_templates(query_plan)

        for competitor in targets:
            try:
                enriched += self._enrich_business_competitor(competitor, evidence, query_templates)
            except Exception as exc:
                warnings.append(f"Could not enrich competitor {competitor.name}: {exc}")

        for product in product_targets:
            try:
                enriched += self._enrich_product_competitor(product, evidence, query_templates)
            except Exception as exc:
                warnings.append(f"Could not enrich product competitor {product.name}: {exc}")

        if not self.settings.enable_google_selenium:
            for name in [item.name for item in targets] + [_brand_name(item) for item in product_targets]:
                if name:
                    evidence.extend(_manual_enrichment_links(name, self.search_client, query_templates))

        return SourcePayload(
            status=SourceStatus(
                source=self.name,
                state=SourceState.READY if enriched else SourceState.PARTIAL,
                message="Enriched top competitors with official site, founded/start signals, and selling-channel searches." if enriched else "Generated competitor enrichment search links.",
                records=enriched,
            ),
            evidence=evidence,
            warnings=warnings,
        )

    def _enrich_business_competitor(self, competitor: CompetitorProfile, evidence: list[EvidenceItem], query_templates: list[str]) -> int:
        name = competitor.name
        enriched = 0

        site_query = _render_named_query(name, query_templates, ["official", "website"], default=f"{name} official website")
        site_results = self.search_client.search(site_query, max_results=3)
        if site_results:
            competitor.website = competitor.website or _first_official_url(site_results)
            competitor.domain = competitor.domain or _domain(competitor.website)
            enriched += 1
            evidence.append(_evidence(name, "official website", site_results, site_query))

        started_query = _render_named_query(name, query_templates, ["founded", "start", "started"], default=f"when did {name} start founded")
        started_results = self.search_client.search(started_query, max_results=3)
        if started_results:
            competitor.founded_year = competitor.founded_year or _extract_year(started_results)
            competitor.founded_summary = competitor.founded_summary or _best_summary(started_results)
            enriched += 1
            evidence.append(_evidence(name, "started or founded", started_results, started_query))

        sell_query = _render_named_query(name, query_templates, ["sell", "retailer", "buy", "where"], default=f"where does {name} sell locations online store")
        sell_results = self.search_client.search(sell_query, max_results=3)
        if sell_results:
            competitor.selling_channels = _channels_from_results(sell_results)
            enriched += 1
            evidence.append(_evidence(name, "where they sell", sell_results, sell_query))

        return enriched

    def _enrich_product_competitor(self, product: ProductCompetitor, evidence: list[EvidenceItem], query_templates: list[str]) -> int:
        brand = _brand_name(product)
        if not brand:
            return 0
        enriched = 0

        site_query = _render_named_query(brand, query_templates, ["official", "website"], default=f"{brand} official website")
        site_results = self.search_client.search(site_query, max_results=3)
        if site_results:
            product.brand_site_url = product.brand_site_url or _first_official_url(site_results)
            enriched += 1
            evidence.append(_evidence(brand, "official website", site_results, site_query))

        started_query = _render_named_query(brand, query_templates, ["founded", "start", "started"], default=f"when did {brand} start founded")
        started_results = self.search_client.search(started_query, max_results=3)
        if started_results:
            product.founded_year = product.founded_year or _extract_year(started_results)
            product.founded_summary = product.founded_summary or _best_summary(started_results)
            enriched += 1
            evidence.append(_evidence(brand, "started or founded", started_results, started_query))

        sell_query = _render_named_query(brand, query_templates, ["sell", "retailer", "buy", "where"], default=f"where does {brand} sell buy retailers Amazon Walmart Target")
        sell_results = self.search_client.search(sell_query, max_results=4)
        if sell_results:
            product.selling_channels = _channels_from_results(sell_results)
            enriched += 1
            evidence.append(_evidence(brand, "where they sell", sell_results, sell_query))

        return enriched


def _top_product_brands(products: list[ProductCompetitor], limit: int) -> list[ProductCompetitor]:
    seen: set[str] = set()
    selected: list[ProductCompetitor] = []
    for product in sorted(products, key=lambda item: item.estimated_monthly_revenue or 0, reverse=True):
        brand = _brand_name(product)
        if not brand or brand.lower() in seen:
            continue
        seen.add(brand.lower())
        selected.append(product)
        if len(selected) >= limit:
            break
    return selected


def _brand_name(product: ProductCompetitor) -> str:
    if product.brand:
        return product.brand.strip()
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9&'-]*", product.name)
    if not words:
        return ""
    if len(words[0]) <= 2 and len(words) > 1:
        return " ".join(words[:2])
    return words[0]


def _manual_enrichment_links(name: str, search_client: GoogleSearchClient, query_templates: list[str] | None = None) -> list[EvidenceItem]:
    queries = _render_all_named_queries(
        name,
        query_templates
        or [
            "<competitor name> official website",
            "when did <competitor name> start founded",
            "where does <brand name> sell buy retailers",
        ],
    )
    return [
        EvidenceItem(
            source_name="Competitor Enrichment",
            title=f"Manual enrichment search: {query}",
            url=search_client.manual_url(query),
            summary="Selenium Google search is disabled or unavailable; use this search to verify competitor site, start date, and selling channels.",
            confidence=Confidence.LOW,
            data={"query": query},
        )
        for query in queries
    ]


def _evidence(name: str, research_type: str, results: list[dict[str, str]], query: str) -> EvidenceItem:
    top = results[0]
    return EvidenceItem(
        source_name="Competitor Enrichment",
        title=f"{name}: {research_type}",
        url=top.get("url"),
        summary=_best_summary(results),
        confidence=Confidence.MEDIUM,
        data={"research_type": research_type, "query": query, "results": results},
    )


def _enrichment_templates(query_plan: ResearchQueryPlan | None) -> list[str]:
    if not query_plan or not query_plan.competitor_enrichment_queries:
        return [
            "<competitor name> official website",
            "when did <competitor name> start founded",
            "where does <brand name> sell buy retailers",
        ]
    return [item.query for item in sorted(query_plan.competitor_enrichment_queries, key=lambda spec: spec.priority, reverse=True) if item.query.strip()]


def _render_named_query(name: str, templates: list[str], required_terms: list[str], default: str) -> str:
    for template in templates:
        lower = template.lower()
        if any(term in lower for term in required_terms):
            return _render_template(name, template)
    return default


def _render_all_named_queries(name: str, templates: list[str]) -> list[str]:
    queries = [_render_template(name, template) for template in templates]
    seen: set[str] = set()
    deduped: list[str] = []
    for query in queries:
        key = query.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(query)
    return deduped


def _render_template(name: str, template: str) -> str:
    rendered = template.replace("<competitor name>", name).replace("<brand name>", name)
    if "<" in rendered or ">" in rendered:
        rendered = re.sub(r"<[^>]+>", name, rendered)
    if name.lower() not in rendered.lower():
        rendered = f"{name} {rendered}"
    return " ".join(rendered.split())


def _first_official_url(results: list[dict[str, str]]) -> str | None:
    for item in results:
        url = item.get("url")
        if url and not _is_marketplace_or_social(url):
            return url
    return results[0].get("url") if results else None


def _channels_from_results(results: list[dict[str, str]]) -> list[str]:
    channels: list[str] = []
    for item in results:
        url = item.get("url") or ""
        domain = _domain(url)
        title = item.get("title") or domain or url
        channel = domain or title
        if channel and channel not in channels:
            channels.append(channel)
    return channels[:6]


def _best_summary(results: list[dict[str, str]]) -> str:
    for item in results:
        text = " ".join(part for part in [item.get("title", ""), item.get("snippet", "")] if part).strip()
        if text:
            return text[:700]
    return ""


def _extract_year(results: list[dict[str, str]]) -> int | None:
    text = " ".join(" ".join([item.get("title", ""), item.get("snippet", "")]) for item in results)
    patterns = [
        r"(?:founded|started|established|launched|since)\D{0,25}(18\d{2}|19\d{2}|20\d{2})",
        r"(18\d{2}|19\d{2}|20\d{2})\D{0,25}(?:founded|started|established|launched)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            year = int(match.group(1))
            if 1800 <= year <= 2026:
                return year
    return None


def _domain(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    domain = parsed.netloc.lower()
    if domain.startswith("www."):
        domain = domain[4:]
    return domain or None


def _is_marketplace_or_social(url: str) -> bool:
    domain = _domain(url) or ""
    blocked = {"amazon.", "walmart.", "target.", "etsy.", "ebay.", "instagram.", "facebook.", "tiktok.", "linkedin.", "youtube."}
    return any(part in domain for part in blocked)
