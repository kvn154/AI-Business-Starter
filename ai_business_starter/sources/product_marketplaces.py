from __future__ import annotations

import glob
import re
from pathlib import Path

import pandas as pd

from ai_business_starter.analysis.sales import estimate_monthly_units, estimate_revenue, parse_bought_past_month, parse_bsr, parse_count, parse_money
from ai_business_starter.core.config import ROOT_DIR, Settings
from ai_business_starter.core.models import BusinessBrief, Confidence, EvidenceItem, ProductCompetitor, ResearchQueryPlan, SourceState, SourceStatus
from ai_business_starter.sources.base import SourcePayload, skipped


WEAK_PRODUCT_TOKENS = {
    "amazon",
    "best",
    "brand",
    "branded",
    "bsr",
    "business",
    "buy",
    "custom",
    "for",
    "high",
    "label",
    "online",
    "open",
    "private",
    "product",
    "review",
    "reviews",
    "sell",
    "seller",
    "shop",
    "sponsored",
    "start",
    "store",
    "stores",
    "workers",
}


class ProductMarketplaceSource:
    name = "Product Marketplaces"

    def __init__(self, settings: Settings):
        self.settings = settings

    def collect(self, brief: BusinessBrief, query_plan: ResearchQueryPlan | None = None) -> SourcePayload:
        if not brief.is_product:
            return skipped(self.name, "Prompt does not appear to describe a physical product.")

        keywords = _amazon_keywords(brief, query_plan, self.settings.max_scraper_keywords)
        products: list[dict] = []
        warnings: list[str] = []
        source_state = SourceState.PARTIAL
        message_parts: list[str] = []

        if self.settings.enable_live_scrapers:
            try:
                products.extend(self._scrape_amazon(keywords))
                source_state = SourceState.READY
                message_parts.append("Live Amazon Selenium scraper ran.")
            except Exception as exc:
                warnings.append(f"Amazon live scraper failed: {exc}")
                message_parts.append("Live Amazon scraper failed.")

        if self.settings.use_cached_marketplace_data:
            cached = self._load_cached_amazon_products(brief, keywords)
            products.extend(cached)
            if cached:
                message_parts.append(f"Loaded {len(cached)} cached marketplace records.")

        product_competitors = _records_to_product_competitors(products)
        evidence = [
            EvidenceItem(
                source_name=self.name,
                title="Amazon competitor product intelligence",
                summary=f"Found {len(product_competitors)} product competitors with images, price/review signals, and estimated sales where possible.",
                confidence=Confidence.MEDIUM if product_competitors else Confidence.LOW,
                data={"product_count": len(product_competitors), "keywords": keywords, "query_plan_used": bool(query_plan and query_plan.amazon_queries)},
            )
        ]

        if not product_competitors and not message_parts:
            message_parts.append("No live or cached marketplace records were collected.")

        return SourcePayload(
            status=SourceStatus(
                source=self.name,
                state=source_state if product_competitors else SourceState.PARTIAL,
                message=" ".join(message_parts),
                records=len(product_competitors),
            ),
            evidence=evidence,
            product_competitors=product_competitors,
            warnings=warnings,
        )

    def _scrape_amazon(self, keywords: list[str]) -> list[dict]:
        from Amazon_scraping.Scrapers.AmazonScraper import AmazonScraper

        scraper = AmazonScraper(headless=True)
        try:
            return scraper.scrape_keywords(keywords, max_pages=1)
        finally:
            scraper.close()

    def _load_cached_amazon_products(self, brief: BusinessBrief, planned_keywords: list[str]) -> list[dict]:
        match_tokens = _specific_product_tokens(brief, planned_keywords)
        if len(match_tokens) < 2:
            return []
        files = _cached_marketplace_files()
        records: list[dict] = []
        for file_path in files:
            try:
                df = pd.read_csv(file_path, nrows=500)
            except Exception:
                continue
            if df.empty:
                continue
            df = df.fillna("")
            mask = pd.Series(False, index=df.index)
            text_columns = [col for col in df.columns if col.lower() in {"name", "title", "description", "keyword", "category", "amazon_name"}]
            if text_columns:
                combined = df[text_columns].astype(str).agg(" ".join, axis=1).str.lower()
                mask = combined.apply(lambda text: _matches_product_tokens(text, match_tokens))
                df = df[mask]
            if df.empty:
                continue
            for row in df.head(80).to_dict("records"):
                row["_cached_file"] = str(file_path)
                records.append(row)
            if len(records) >= 160:
                break
        return records


def _amazon_keywords(brief: BusinessBrief, query_plan: ResearchQueryPlan | None = None, limit: int = 3) -> list[str]:
    if query_plan and query_plan.amazon_queries:
        planned = [item.query.strip() for item in sorted(query_plan.amazon_queries, key=lambda spec: spec.priority, reverse=True) if item.query.strip()]
        if planned:
            return _dedupe_terms(planned)[:limit]
    return _dedupe_terms([*brief.product_keywords, *brief.competitor_terms, brief.idea])[:limit]


def _dedupe_terms(terms: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for term in terms:
        clean = str(term).strip()
        key = clean.lower()
        if not clean or key in seen:
            continue
        seen.add(key)
        deduped.append(clean)
    return deduped


def _specific_product_tokens(brief: BusinessBrief, planned_keywords: list[str]) -> list[str]:
    raw_terms = [*brief.product_keywords[:4], *planned_keywords[:2]]
    tokens: list[str] = []
    for term in raw_terms:
        for token in re.findall(r"[a-z0-9]+", str(term).lower()):
            if len(token) <= 2 or token in WEAK_PRODUCT_TOKENS:
                continue
            if token not in tokens:
                tokens.append(token)
    return tokens[:8]


def _matches_product_tokens(text: str, tokens: list[str]) -> bool:
    present = sum(1 for token in tokens if token in text)
    return present >= 2


def _cached_marketplace_files() -> list[Path]:
    patterns = [
        ROOT_DIR / "Amazon_scraping" / "*.csv",
        ROOT_DIR / "Amazon_scraping" / "scraped_data" / "*.csv",
        ROOT_DIR / "Amazon_scraping" / "scraped_data" / "data_15_11" / "*.csv",
        ROOT_DIR / "Amazon_scraping" / "Scraped_data_test_2" / "*.csv",
        ROOT_DIR / "Amazon_scraping" / "Scraped_data_test_3" / "*.csv",
        ROOT_DIR / "Amazon_scraping" / "clean_data" / "*.csv",
    ]
    files: list[Path] = []
    for pattern in patterns:
        files.extend(Path(path) for path in glob.glob(str(pattern)))
    return sorted(files, key=lambda path: path.stat().st_mtime if path.exists() else 0, reverse=True)


def _records_to_product_competitors(records: list[dict]) -> list[ProductCompetitor]:
    competitors: list[ProductCompetitor] = []
    seen: set[str] = set()
    for record in records:
        name = _first(record, "name", "title", "amazon_name", "product_name")
        if not name or str(name).strip().upper() == "N/A":
            continue
        asin = _first(record, "asin", "amazon_asin")
        url = _first(record, "product_url", "amazon_url", "url")
        image_url = _first(record, "image_url", "primary_image", "amazon_image_url")
        key = str(asin or url or name).lower()
        if key in seen:
            continue
        seen.add(key)

        price = parse_money(_first(record, "price", "amazon_price", "current_price", "discounted_price"))
        rating = parse_money(_first(record, "rating", "amazon_rating"))
        review_count = parse_count(_first(record, "num_reviews", "rating_count", "reviews"))
        bought = parse_bought_past_month(_first(record, "num_purchases", "bought_past_month"))
        bsr = parse_bsr(_first(record, "bsr", "best_sellers_rank", "rank", "sales_rank"))
        estimated_units, sales_indicator = estimate_monthly_units(price, bought, bsr, review_count)
        revenue = estimate_revenue(price, estimated_units)
        sponsored = str(_first(record, "sponsored", "ad", "is_sponsored") or "").lower()

        competitors.append(
            ProductCompetitor(
                name=str(name).strip(),
                marketplace="Amazon",
                brand=_clean_optional(_first(record, "brand")),
                asin=_clean_optional(asin),
                url=_clean_optional(url),
                image_url=_clean_optional(image_url),
                price=price,
                rating=rating,
                review_count=review_count,
                bsr=bsr,
                bsr_category=_clean_optional(_first(record, "bsr_category", "category")),
                bought_past_month=bought,
                estimated_monthly_units=estimated_units,
                estimated_monthly_revenue=revenue,
                sales_indicator=sales_indicator,
                ad_signal="Sponsored listing observed" if sponsored in {"yes", "true", "1", "sponsored"} else "",
                source="Amazon scrape/cache",
                confidence=Confidence.MEDIUM if bought or bsr else Confidence.LOW,
                evidence_urls=[url for url in [url, image_url, _first(record, "_cached_file")] if url],
            )
        )
    return competitors[:50]


def _first(record: dict, *keys: str):
    lower_lookup = {str(key).lower(): value for key, value in record.items()}
    for key in keys:
        value = lower_lookup.get(key.lower())
        if value is not None and str(value).strip() and str(value).strip().upper() != "N/A":
            return value
    return None


def _clean_optional(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text and text.upper() != "N/A" else None
