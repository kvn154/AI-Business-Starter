from __future__ import annotations

import re
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

from ai_business_starter.analysis.scoring import score_supplier
from ai_business_starter.core.config import Settings
from ai_business_starter.core.models import BusinessBrief, Confidence, EvidenceItem, ResearchQueryPlan, SourceState, SourceStatus, SupplierCandidate
from ai_business_starter.sources.base import SourcePayload, skipped


PLATFORMS = {
    "Alibaba": "https://www.alibaba.com/trade/search?SearchText={query}",
    "Global Sources": "https://www.globalsources.com/search?query={query}",
    "Made-in-China": "https://www.made-in-china.com/products-search/hot-china-products/{slug}.html",
    "Thomasnet": "https://www.thomasnet.com/search.html?cov=NA&what={query}",
}


class ManufacturerSourcingSource:
    name = "Manufacturer Sourcing"

    def __init__(self, settings: Settings):
        self.settings = settings

    def collect(self, brief: BusinessBrief, query_plan: ResearchQueryPlan | None = None) -> SourcePayload:
        if not brief.is_product:
            return skipped(self.name, "Prompt does not appear to describe a manufacturable physical product.")

        query = _query(brief, query_plan)
        suppliers = self._candidate_search_pages(query, brief)
        evidence = [
            EvidenceItem(
                source_name=self.name,
                title="Manufacturer sourcing search pages",
                summary=f"Generated supplier search pages for {query} across Alibaba, Global Sources, Made-in-China, and Thomasnet.",
                confidence=Confidence.MEDIUM,
                data={"query": query, "platforms": list(PLATFORMS), "query_plan_used": bool(query_plan and query_plan.sourcing_queries)},
            )
        ]

        for supplier in suppliers:
            supplier = score_supplier(supplier, desired_quantity=brief.desired_quantity)

        return SourcePayload(
            status=SourceStatus(source=self.name, state=SourceState.READY, records=len(suppliers)),
            evidence=evidence,
            suppliers=sorted(suppliers, key=lambda item: item.sourcing_score, reverse=True),
        )

    def _candidate_search_pages(self, query: str, brief: BusinessBrief) -> list[SupplierCandidate]:
        encoded = quote_plus(query)
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", query).strip("-")
        suppliers = [
            SupplierCandidate(
                name=f"{platform} supplier search for {query}",
                platform=platform,
                url=template.format(query=encoded, slug=slug),
                country="China" if platform in {"Alibaba", "Global Sources", "Made-in-China"} else "North America",
                manufacturer_type="unknown",
                oem_odm=True if platform in {"Alibaba", "Global Sources", "Made-in-China"} else None,
                sample_available=True if platform == "Alibaba" else None,
                buyer_protection=True if platform in {"Alibaba", "Made-in-China"} else None,
                customization_options=["Private label", "Packaging", "Material/spec customization"],
                notes="Search result page. Verify supplier details before purchase or RFQ.",
                evidence_urls=[template.format(query=encoded, slug=slug)],
            )
            for platform, template in PLATFORMS.items()
        ]

        # Best effort static parsing. Many sourcing sites are dynamic, so failures are non-fatal.
        for supplier in list(suppliers):
            parsed = self._parse_first_static_matches(supplier.url, supplier.platform, query)
            suppliers.extend(parsed)

        return suppliers[:16]

    def _parse_first_static_matches(self, url: str, platform: str, query: str) -> list[SupplierCandidate]:
        try:
            response = requests.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 AI Business Starter"},
                timeout=min(self.settings.request_timeout_seconds, 12),
            )
            response.raise_for_status()
        except Exception:
            return []

        soup = BeautifulSoup(response.text, "html.parser")
        candidates: list[SupplierCandidate] = []
        for anchor in soup.find_all("a", href=True):
            text = " ".join(anchor.get_text(" ", strip=True).split())
            if not text or len(text) < 8 or len(text) > 120:
                continue
            if not _looks_supplier_related(text, query):
                continue
            href = anchor["href"]
            if href.startswith("//"):
                href = "https:" + href
            elif href.startswith("/"):
                href = _origin(url) + href
            price_low, price_high = _price_range_from_nearby_text(anchor)
            candidates.append(
                SupplierCandidate(
                    name=text,
                    platform=platform,
                    url=href,
                    country="China" if platform in {"Alibaba", "Global Sources", "Made-in-China"} else "North America",
                    manufacturer_type="unknown",
                    oem_odm=_contains_any(text, ["oem", "odm", "custom", "private label"]),
                    unit_price_min=price_low,
                    unit_price_max=price_high,
                    buyer_protection=platform in {"Alibaba", "Made-in-China"},
                    customization_options=["Review supplier page for customization options"],
                    notes="Parsed from static search results; verify manually.",
                    evidence_urls=[href],
                )
            )
            if len(candidates) >= 3:
                break
        return candidates


def build_rfq_draft(brief: BusinessBrief, suppliers: list[SupplierCandidate]) -> str:
    product = _query(brief)
    quantity = brief.desired_quantity or 100
    supplier_hint = suppliers[0].name if suppliers else "your team"
    return f"""Subject: RFQ for {product}

Hello {supplier_hint},

I am researching suppliers for a new product launch and would like a quotation for:

- Product: {product}
- Target first order quantity: {quantity} units
- Branding/private label: Yes, please quote logo and packaging options
- Materials/specifications: Please recommend standard materials and any available customization options
- Sample request: Please quote sample cost, sample lead time, and express shipping cost
- Certifications: Please list relevant certifications and compliance documents
- Production lead time: Please provide lead time after sample approval
- Shipping destination: {brief.city or brief.country}
- Pricing: Please quote EXW and FOB pricing with price breaks at 100, 500, 1000, and 5000 units
- Quality control: Please confirm inspection options and acceptable quality limit process

Please include product photos, catalog/spec sheet, MOQ, payment terms, warranty/return policy, and whether you are the manufacturer or a trading company.

Thank you."""


def _query(brief: BusinessBrief, query_plan: ResearchQueryPlan | None = None) -> str:
    if query_plan and query_plan.sourcing_queries:
        queries = [item.query.strip() for item in sorted(query_plan.sourcing_queries, key=lambda spec: spec.priority, reverse=True) if item.query.strip()]
        if queries:
            return queries[0]
    return (brief.product_keywords[0] if brief.product_keywords else brief.competitor_terms[0] if brief.competitor_terms else brief.idea).strip()


def _looks_supplier_related(text: str, query: str) -> bool:
    lower = text.lower()
    query_words = [word for word in re.findall(r"[a-z0-9]+", query.lower()) if len(word) > 2]
    return any(word in lower for word in query_words) or _contains_any(lower, ["factory", "manufacturer", "supplier", "wholesale", "oem", "odm"])


def _contains_any(text: str, needles: list[str]) -> bool:
    lower = text.lower()
    return any(needle in lower for needle in needles)


def _origin(url: str) -> str:
    match = re.match(r"^(https?://[^/]+)", url)
    return match.group(1) if match else ""


def _price_range_from_nearby_text(anchor) -> tuple[float | None, float | None]:
    texts = [anchor.get_text(" ", strip=True)]
    try:
        parent = anchor
        for _ in range(3):
            parent = parent.parent
            if parent is None:
                break
            texts.append(parent.get_text(" ", strip=True))
    except Exception:
        pass
    text = " ".join(texts)
    prices = _prices_from_text(text)
    if not prices:
        return None, None
    return min(prices), max(prices)


def _prices_from_text(text: str) -> list[float]:
    prices: list[float] = []
    for match in re.finditer(r"(?:US\s*\$|USD|\$)\s*(\d+(?:\.\d{1,2})?)\s*(?:-|to|~)?\s*(?:(?:US\s*\$|USD|\$)\s*)?(\d+(?:\.\d{1,2})?)?", text, re.IGNORECASE):
        first = _safe_float(match.group(1))
        second = _safe_float(match.group(2))
        if first is not None and 0.01 <= first <= 100000:
            prices.append(first)
        if second is not None and 0.01 <= second <= 100000:
            prices.append(second)
    return prices[:8]


def _safe_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None
