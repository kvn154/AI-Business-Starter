from __future__ import annotations

import re
from urllib.parse import urlparse

import requests

from ai_business_starter.core.config import Settings
from ai_business_starter.core.models import BusinessBrief, CompetitorProfile, Confidence, EvidenceItem, ResearchQueryPlan, SourceState, SourceStatus
from ai_business_starter.sources.base import SourcePayload, errored, skipped


PLACES_TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
PLACES_DETAILS_URL = "https://places.googleapis.com/v1/places/{place_id}"
AREA_INSIGHTS_URL = "https://areainsights.googleapis.com/v1:computeInsights"

TYPE_MAP = {
    "cafe": "cafe",
    "coffee": "cafe",
    "restaurant": "restaurant",
    "bakery": "bakery",
    "salon": "beauty_salon",
    "barber": "hair_care",
    "gym": "gym",
    "spa": "spa",
    "clinic": "doctor",
    "store": "store",
    "shop": "store",
    "clothing": "clothing_store",
}


class GooglePlacesSource:
    name = "Google Places"

    def __init__(self, settings: Settings):
        self.settings = settings

    def collect(self, brief: BusinessBrief, query_plan: ResearchQueryPlan | None = None) -> SourcePayload:
        if not self.settings.google_maps_api_key:
            return skipped(self.name, "GOOGLE_MAPS_API_KEY is not configured.")
        if not brief.city and not brief.is_physical:
            return skipped(self.name, "No physical location was detected in the prompt.")

        try:
            competitors = self._search_text(brief, query_plan)
            evidence = self._build_evidence(brief, competitors, query_plan)
            count_evidence = self._aggregate_count(brief)
            if count_evidence:
                evidence.append(count_evidence)
            return SourcePayload(
                status=SourceStatus(source=self.name, state=SourceState.READY, records=len(competitors) + len(evidence)),
                evidence=evidence,
                competitors=competitors,
            )
        except Exception as exc:
            return errored(self.name, f"Google Places collection failed: {exc}")

    def _headers(self, field_mask: str) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.settings.google_maps_api_key,
            "X-Goog-FieldMask": field_mask,
        }

    def _search_text(self, brief: BusinessBrief, query_plan: ResearchQueryPlan | None = None) -> list[CompetitorProfile]:
        query = _maps_query(brief, query_plan)
        body = {"textQuery": query, "maxResultCount": 12}
        fields = "places.id,places.displayName,places.formattedAddress,places.location,places.rating,places.userRatingCount,places.websiteUri,places.googleMapsUri"
        response = requests.post(
            PLACES_TEXT_SEARCH_URL,
            headers=self._headers(fields),
            json=body,
            timeout=self.settings.request_timeout_seconds,
        )
        response.raise_for_status()
        places = response.json().get("places", [])
        competitors: list[CompetitorProfile] = []
        for place in places:
            name = place.get("displayName", {}).get("text") or "Unnamed competitor"
            website = place.get("websiteUri")
            maps_url = place.get("googleMapsUri")
            location = place.get("location") or {}
            competitors.append(
                CompetitorProfile(
                    name=name,
                    domain=_domain(website),
                    website=website,
                    location=place.get("formattedAddress"),
                    latitude=location.get("latitude"),
                    longitude=location.get("longitude"),
                    rating=place.get("rating"),
                    review_count=place.get("userRatingCount"),
                    missing_website=not bool(website),
                    source=self.name,
                    evidence_urls=[url for url in [website, maps_url] if url],
                )
            )
        return competitors

    def _aggregate_count(self, brief: BusinessBrief) -> EvidenceItem | None:
        place_type = _place_type(brief)
        if not place_type or not brief.city:
            return None

        body = {
            "insights": ["INSIGHT_COUNT"],
            "filter": {
                "locationFilter": {"region": {"place": brief.city}},
                "typeFilter": {"includedTypes": [place_type]},
            },
        }
        try:
            response = requests.post(
                AREA_INSIGHTS_URL,
                headers=self._headers("*"),
                json=body,
                timeout=self.settings.request_timeout_seconds,
            )
            response.raise_for_status()
            data = response.json()
            count = data.get("count") or data.get("insightCount") or _first_number(data)
            return EvidenceItem(
                source_name=self.name,
                title=f"Local density for {place_type}",
                summary=f"Places Aggregate returned an estimated count of {count} matching places for {brief.city}.",
                confidence=Confidence.MEDIUM,
                data={"place_type": place_type, "count": count, "raw": data},
            )
        except Exception as exc:
            return EvidenceItem(
                source_name=self.name,
                title="Local density unavailable",
                summary=f"Could not collect Places Aggregate density: {exc}",
                confidence=Confidence.LOW,
                data={"place_type": place_type},
            )

    def _build_evidence(self, brief: BusinessBrief, competitors: list[CompetitorProfile], query_plan: ResearchQueryPlan | None = None) -> list[EvidenceItem]:
        if not competitors:
            return [
                EvidenceItem(
                    source_name=self.name,
                    title="No local competitors found",
                    summary="Google Places did not return competitors for the detected query.",
                    confidence=Confidence.LOW,
                )
            ]
        missing = sum(1 for competitor in competitors if competitor.missing_website)
        avg_rating = sum(c.rating or 0 for c in competitors) / max(1, sum(1 for c in competitors if c.rating))
        return [
            EvidenceItem(
                source_name=self.name,
                title="Local competitor snapshot",
                summary=f"Found {len(competitors)} local competitors; {missing} appear to lack a website. Average visible rating is {avg_rating:.1f}.",
                confidence=Confidence.MEDIUM,
                data={"competitor_count": len(competitors), "missing_websites": missing, "average_rating": avg_rating, "query": _maps_query(brief, query_plan), "query_plan_used": bool(query_plan and query_plan.maps_queries)},
            )
        ]


def _place_type(brief: BusinessBrief) -> str | None:
    text = " ".join([brief.idea, *brief.competitor_terms]).lower()
    for key, value in TYPE_MAP.items():
        if re.search(rf"\b{re.escape(key)}\b", text):
            return value
    return None


def _maps_query(brief: BusinessBrief, query_plan: ResearchQueryPlan | None = None) -> str:
    if query_plan and query_plan.maps_queries:
        queries = [item.query.strip() for item in sorted(query_plan.maps_queries, key=lambda spec: spec.priority, reverse=True) if item.query.strip()]
        if queries:
            return queries[0]
    term = brief.competitor_terms[0] if brief.competitor_terms else brief.idea
    return f"{term} in {brief.city}" if brief.city and brief.city.lower() not in term.lower() else term


def _domain(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    domain = parsed.netloc.lower()
    if domain.startswith("www."):
        domain = domain[4:]
    return domain or None


def _first_number(data) -> int | float | None:
    if isinstance(data, dict):
        for value in data.values():
            found = _first_number(value)
            if found is not None:
                return found
    elif isinstance(data, list):
        for value in data:
            found = _first_number(value)
            if found is not None:
                return found
    elif isinstance(data, (int, float)):
        return data
    return None
