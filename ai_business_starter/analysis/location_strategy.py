from __future__ import annotations

import re
from collections import defaultdict
from statistics import mean
from urllib.parse import quote_plus

from ai_business_starter.core.models import CompetitorProfile, Confidence, EvidenceItem, LocationRecommendation, ResearchResult


def build_location_strategy(result: ResearchResult) -> ResearchResult:
    brief = result.brief
    if not brief.is_physical and not brief.city:
        return result

    local_competitors = [competitor for competitor in result.competitors if competitor.location or competitor.latitude is not None]
    if not local_competitors:
        result.location_recommendations = _manual_map_recommendations(result)
    else:
        result.location_recommendations = _zone_recommendations(result, local_competitors)

    if result.location_recommendations:
        best = result.location_recommendations[0]
        result.evidence.append(
            EvidenceItem(
                source_name="Location Strategy",
                title="Physical store concentration and site-selection guidance",
                summary=f"Generated {len(result.location_recommendations)} location recommendations. Top recommendation: {best.area_name} - {best.recommendation}",
                confidence=best.confidence,
                data={"recommendations": [item.model_dump(mode="json") for item in result.location_recommendations]},
            )
        )
    return result


def _zone_recommendations(result: ResearchResult, competitors: list[CompetitorProfile]) -> list[LocationRecommendation]:
    grouped: dict[str, list[CompetitorProfile]] = defaultdict(list)
    for competitor in competitors:
        grouped[_area_name(competitor, result.brief.city)].append(competitor)

    zones = []
    for area_name, items in grouped.items():
        avg_rating = _avg_rating(items)
        missing_websites = sum(1 for item in items if item.missing_website)
        zones.append((area_name, items, avg_rating, missing_websites))

    zones.sort(key=lambda item: (_opportunity_rank(item[1], item[2], item[3]), -len(item[1])), reverse=True)
    recommendations: list[LocationRecommendation] = []
    for area_name, items, avg_rating, missing_websites in zones[:6]:
        recommendations.append(
            LocationRecommendation(
                area_name=area_name,
                recommendation=_recommendation_for_zone(len(items), avg_rating, missing_websites),
                reason=_reason_for_zone(len(items), avg_rating, missing_websites),
                competitor_count=len(items),
                average_rating=avg_rating,
                missing_website_count=missing_websites,
                map_url=_maps_url(result, area_name),
                confidence=Confidence.MEDIUM if any(item.latitude is not None for item in items) else Confidence.LOW,
            )
        )

    most_saturated = max(zones, key=lambda item: len(item[1]))
    if most_saturated and most_saturated[0] not in {item.area_name for item in recommendations[:3]}:
        area_name, items, avg_rating, missing_websites = most_saturated
        recommendations.append(
            LocationRecommendation(
                area_name=f"{area_name} saturation check",
                recommendation="Treat this as a caution zone unless rent is favorable or the concept is sharply differentiated.",
                reason=f"This area has the highest visible concentration with {len(items)} competitors in the returned Places sample.",
                competitor_count=len(items),
                average_rating=avg_rating,
                missing_website_count=missing_websites,
                map_url=_maps_url(result, area_name),
                confidence=Confidence.MEDIUM,
            )
        )

    return recommendations[:7]


def _manual_map_recommendations(result: ResearchResult) -> list[LocationRecommendation]:
    city = result.brief.city or "target city"
    term = _store_term(result)
    return [
        LocationRecommendation(
            area_name=city,
            recommendation="Run a map concentration check before choosing a lease.",
            reason="Google Places data was unavailable, so the report cannot safely rank neighborhoods yet. Start by opening the competitor-density map link and count direct competitors around target corridors.",
            map_url=f"https://www.google.com/maps/search/{quote_plus(term + ' near ' + city)}",
            confidence=Confidence.LOW,
        ),
        LocationRecommendation(
            area_name=f"{city} adjacent corridors",
            recommendation="Look for adjacent commercial corridors with demand generators but fewer direct competitors.",
            reason="Good physical-store sites usually balance visibility and foot traffic against direct nearby competition. Check offices, apartments, schools, gyms, transit stops, hospitals, or complementary stores depending on the concept.",
            map_url=f"https://www.google.com/maps/search/{quote_plus('commercial retail corridors apartments offices schools near ' + city)}",
            confidence=Confidence.LOW,
        ),
    ]


def _opportunity_rank(items: list[CompetitorProfile], avg_rating: float | None, missing_websites: int) -> float:
    score = 50
    score -= min(30, len(items) * 4)
    if avg_rating is not None:
        score += max(-15, min(15, (4.2 - avg_rating) * 10))
    score += min(20, missing_websites * 5)
    return score


def _recommendation_for_zone(count: int, avg_rating: float | None, missing_websites: int) -> str:
    if count >= 5 and avg_rating and avg_rating >= 4.4:
        return "Avoid the center of this cluster unless the offer is meaningfully different."
    if missing_websites >= 2:
        return "Promising test area: competitors show weak web presence."
    if avg_rating is not None and avg_rating < 4.1:
        return "Promising test area: visible competitors have weaker reputation signals."
    if count <= 2:
        return "Possible white-space area; validate foot traffic and rent before committing."
    return "Secondary candidate; compare rent, visibility, and complementary demand drivers."


def _reason_for_zone(count: int, avg_rating: float | None, missing_websites: int) -> str:
    rating_text = f"average rating {avg_rating:.1f}" if avg_rating is not None else "no reliable average rating"
    return f"Visible Places sample shows {count} competitors, {rating_text}, and {missing_websites} competitors without a business website."


def _avg_rating(items: list[CompetitorProfile]) -> float | None:
    ratings = [item.rating for item in items if item.rating is not None]
    if not ratings:
        return None
    return round(mean(ratings), 1)


def _area_name(competitor: CompetitorProfile, city: str | None) -> str:
    if competitor.location:
        parts = [part.strip() for part in competitor.location.split(",") if part.strip()]
        for part in parts:
            if city and city.lower() in part.lower():
                index = parts.index(part)
                if index > 0:
                    return parts[index - 1]
            if _looks_like_neighborhood(part):
                return part
        if len(parts) >= 2:
            return parts[-2]
        return parts[0]
    if competitor.latitude is not None and competitor.longitude is not None:
        return f"{round(competitor.latitude, 2)}, {round(competitor.longitude, 2)}"
    return city or "Target area"


def _looks_like_neighborhood(text: str) -> bool:
    return bool(re.search(r"\b(district|village|heights|downtown|midtown|uptown|park|market|square|centre|center)\b", text, re.IGNORECASE))


def _maps_url(result: ResearchResult, area_name: str) -> str:
    city = result.brief.city or ""
    term = _store_term(result)
    return f"https://www.google.com/maps/search/{quote_plus(' '.join(part for part in [term, area_name, city] if part))}"


def _store_term(result: ResearchResult) -> str:
    if result.brief.competitor_terms:
        return result.brief.competitor_terms[0]
    if result.brief.service_keywords:
        return " ".join(result.brief.service_keywords[:3])
    return result.brief.idea
