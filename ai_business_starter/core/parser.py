from __future__ import annotations

import re
from collections import Counter

from ai_business_starter.core.models import BusinessBrief, BusinessType


STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "business",
    "for",
    "from",
    "how",
    "i",
    "if",
    "in",
    "is",
    "it",
    "near",
    "of",
    "on",
    "or",
    "start",
    "store",
    "the",
    "to",
    "want",
    "what",
    "with",
}

PHYSICAL_WORDS = {
    "cafe",
    "coffee",
    "restaurant",
    "salon",
    "gym",
    "clinic",
    "shop",
    "retail",
    "bakery",
    "barber",
    "spa",
    "physical",
    "location",
}
PRODUCT_WORDS = {
    "product",
    "sell",
    "amazon",
    "aliexpress",
    "alibaba",
    "manufacture",
    "manufacturer",
    "private label",
    "import",
    "wholesale",
    "sourcing",
    "supplier",
    "custom",
}
SERVICE_WORDS = {"agency", "consulting", "software", "saas", "service", "app", "online"}


def parse_business_prompt(prompt: str, country: str = "US") -> BusinessBrief:
    clean_prompt = " ".join(prompt.strip().split())
    lower = clean_prompt.lower()

    is_physical = any(word in lower for word in PHYSICAL_WORDS) or bool(re.search(r"\b(in|near)\s+[A-Z][A-Za-z .'-]+", clean_prompt))
    has_product_signal = any(word in lower for word in PRODUCT_WORDS)
    is_service = any(word in lower for word in SERVICE_WORDS)
    is_ecommerce = any(word in lower for word in {"ecommerce", "e-commerce", "online store", "amazon", "shopify", "dropship"})

    if is_physical and (has_product_signal or is_ecommerce):
        business_type = BusinessType.HYBRID
    elif is_physical:
        business_type = BusinessType.PHYSICAL_STORE
    elif is_service:
        business_type = BusinessType.ONLINE_SERVICE
    elif has_product_signal or is_ecommerce:
        business_type = BusinessType.ECOMMERCE_PRODUCT
    else:
        business_type = BusinessType.HYBRID

    city = _extract_city(clean_prompt)
    budget_hint = _extract_budget(clean_prompt)
    desired_quantity = _extract_quantity(clean_prompt)
    keywords = _extract_keywords(lower)
    is_product = has_product_signal or business_type in {BusinessType.ECOMMERCE_PRODUCT, BusinessType.HYBRID} and not (is_service and not has_product_signal and not is_physical)
    product_keywords = _product_keywords(keywords, lower) if is_product else []
    service_keywords = [kw for kw in keywords if kw not in product_keywords][:8]
    competitor_terms = _competitor_terms(clean_prompt, keywords, city)

    return BusinessBrief(
        raw_prompt=prompt,
        idea=clean_prompt,
        business_type=business_type,
        city=city,
        country=country.upper(),
        budget_hint=budget_hint,
        is_physical=is_physical,
        is_ecommerce=is_ecommerce,
        is_product=is_product,
        is_service=is_service,
        product_keywords=product_keywords,
        service_keywords=service_keywords,
        competitor_terms=competitor_terms,
        desired_quantity=desired_quantity,
    )


def _extract_city(prompt: str) -> str | None:
    patterns = [
        r"\b(?:in|near|around|city of)\s+([A-Z][A-Za-z .'-]{2,40}?)(?=\s+(?:with|for|and|to|that|where)\b|,|\.|$)",
        r"\b([A-Z][A-Za-z .'-]{2,40}),\s*(?:[A-Z]{2}|Canada|USA|United States)\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, prompt)
        if match:
            city = match.group(1).strip(" .,")
            if city.lower() not in {"amazon", "aliexpress", "alibaba"}:
                return city
    return None


def _extract_budget(prompt: str) -> str | None:
    match = re.search(r"(\$|usd|cad)\s?[\d,]+(?:\.\d+)?|\b[\d,]+\s?(?:usd|cad|dollars)\b", prompt, re.IGNORECASE)
    return match.group(0) if match else None


def _extract_quantity(prompt: str) -> int | None:
    match = re.search(r"\b(\d{2,6})\s?(?:units|pcs|pieces|items|orders)\b", prompt, re.IGNORECASE)
    if not match:
        return None
    try:
        return int(match.group(1).replace(",", ""))
    except ValueError:
        return None


def _extract_keywords(lower_prompt: str) -> list[str]:
    words = re.findall(r"[a-z][a-z0-9'-]{2,}", lower_prompt)
    counts = Counter(word for word in words if word not in STOP_WORDS)
    return [word for word, _ in counts.most_common(12)]


def _product_keywords(keywords: list[str], lower_prompt: str) -> list[str]:
    phrase_match = re.search(r"(?:sell|source|manufacture|make|private label|import)\s+(?:a|an|the)?\s?([a-z0-9 '-]{3,60})", lower_prompt)
    phrases: list[str] = []
    if phrase_match:
        phrase = phrase_match.group(1)
        phrase = re.split(r"\b(?:in|near|for|with|on|from)\b", phrase)[0].strip(" .,-")
        if phrase:
            phrases.append(phrase)
    return (phrases + keywords)[:8]


def _competitor_terms(prompt: str, keywords: list[str], city: str | None) -> list[str]:
    base = " ".join(keywords[:4]).strip()
    terms = []
    if base:
        terms.append(base)
    if city and base:
        terms.append(f"{base} in {city}")
    if city:
        terms.append(f"competitors in {city}")
    terms.extend(keywords[:6])
    deduped: list[str] = []
    for term in terms:
        if term and term not in deduped:
            deduped.append(term)
    return deduped[:10]
