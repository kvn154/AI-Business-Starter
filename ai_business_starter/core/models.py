from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class BusinessType(str, Enum):
    PHYSICAL_STORE = "physical_store"
    ECOMMERCE_PRODUCT = "ecommerce_product"
    ONLINE_SERVICE = "online_service"
    HYBRID = "hybrid"


class SourceState(str, Enum):
    READY = "ready"
    SKIPPED = "skipped"
    PARTIAL = "partial"
    ERROR = "error"


class Confidence(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class BusinessBrief(BaseModel):
    raw_prompt: str
    idea: str
    business_type: BusinessType = BusinessType.HYBRID
    city: str | None = None
    region: str | None = None
    country: str = "US"
    target_customer: str | None = None
    budget_hint: str | None = None
    is_physical: bool = False
    is_ecommerce: bool = False
    is_product: bool = False
    is_service: bool = False
    product_keywords: list[str] = Field(default_factory=list)
    service_keywords: list[str] = Field(default_factory=list)
    competitor_terms: list[str] = Field(default_factory=list)
    desired_quantity: int | None = None


class SourceStatus(BaseModel):
    source: str
    state: SourceState = SourceState.READY
    message: str = ""
    records: int = 0
    collected_at: datetime = Field(default_factory=utc_now)


class QuerySpec(BaseModel):
    target: Literal["google", "amazon", "sourcing", "spyfu", "maps", "competitor_enrichment"]
    query: str
    purpose: str
    priority: int = 5


class ResearchQueryPlan(BaseModel):
    google_queries: list[QuerySpec] = Field(default_factory=list)
    amazon_queries: list[QuerySpec] = Field(default_factory=list)
    sourcing_queries: list[QuerySpec] = Field(default_factory=list)
    spyfu_queries: list[QuerySpec] = Field(default_factory=list)
    maps_queries: list[QuerySpec] = Field(default_factory=list)
    competitor_enrichment_queries: list[QuerySpec] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    generated_by: str = "heuristic"


class EvidenceItem(BaseModel):
    source_name: str
    title: str
    url: str | None = None
    summary: str = ""
    confidence: Confidence = Confidence.MEDIUM
    collected_at: datetime = Field(default_factory=utc_now)
    data: dict[str, Any] = Field(default_factory=dict)


class CompetitorProfile(BaseModel):
    name: str
    domain: str | None = None
    website: str | None = None
    location: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    rating: float | None = None
    review_count: int | None = None
    missing_website: bool = False
    negative_review_themes: list[str] = Field(default_factory=list)
    seo_monthly_clicks: float | None = None
    ppc_keywords: int | None = None
    estimated_ad_budget: float | None = None
    founded_year: int | None = None
    founded_summary: str = ""
    selling_channels: list[str] = Field(default_factory=list)
    source: str = ""
    confidence: Confidence = Confidence.MEDIUM
    evidence_urls: list[str] = Field(default_factory=list)


class ProductCompetitor(BaseModel):
    name: str
    marketplace: str = "Amazon"
    brand: str | None = None
    asin: str | None = None
    url: str | None = None
    image_url: str | None = None
    price: float | None = None
    rating: float | None = None
    review_count: int | None = None
    bsr: int | None = None
    bsr_category: str | None = None
    bought_past_month: int | None = None
    estimated_monthly_units: int | None = None
    estimated_monthly_revenue: float | None = None
    sales_indicator: str = ""
    ad_signal: str = ""
    brand_site_url: str | None = None
    founded_year: int | None = None
    founded_summary: str = ""
    selling_channels: list[str] = Field(default_factory=list)
    source: str = ""
    confidence: Confidence = Confidence.LOW
    evidence_urls: list[str] = Field(default_factory=list)


class SupplierCandidate(BaseModel):
    name: str
    platform: str
    url: str
    country: str | None = None
    manufacturer_type: Literal["manufacturer", "trader", "unknown"] = "unknown"
    oem_odm: bool | None = None
    moq: int | None = None
    sample_available: bool | None = None
    unit_price_min: float | None = None
    unit_price_max: float | None = None
    customization_options: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    lead_time: str | None = None
    shipping_notes: str | None = None
    years_active: int | None = None
    rating: float | None = None
    review_count: int | None = None
    buyer_protection: bool | None = None
    trust_score: float = 0.0
    sourcing_score: float = 0.0
    notes: str = ""
    evidence_urls: list[str] = Field(default_factory=list)


class ProductSourcingOption(BaseModel):
    supplier_name: str
    platform: str
    product_url: str
    estimated_unit_cost: float | None = None
    estimated_landed_cost: float | None = None
    estimated_gross_margin_percent: float | None = None
    margin_notes: str = ""
    confidence: Confidence = Confidence.LOW


class MarketGap(BaseModel):
    title: str
    description: str
    source: str
    confidence: Confidence = Confidence.MEDIUM
    evidence_urls: list[str] = Field(default_factory=list)


class Lead(BaseModel):
    name: str
    lead_type: str
    contact_url: str | None = None
    reason: str = ""
    score: float = 0.0
    confidence: Confidence = Confidence.MEDIUM


class Estimate(BaseModel):
    name: str
    value: str
    range_low: float | None = None
    range_high: float | None = None
    method: str = ""
    confidence: Confidence = Confidence.LOW


class LocationRecommendation(BaseModel):
    area_name: str
    recommendation: str
    reason: str
    competitor_count: int = 0
    average_rating: float | None = None
    missing_website_count: int = 0
    map_url: str | None = None
    confidence: Confidence = Confidence.LOW


class ReportScores(BaseModel):
    opportunity_score: float = 0.0
    demand_score: float = 0.0
    competition_score: float = 0.0
    sourcing_score: float = 0.0
    gap_score: float = 0.0
    verdict: str = "Needs more data"
    rationale: str = ""


class MetricExplanation(BaseModel):
    metric: str
    label: str
    score: float
    meaning: str
    method: str
    evidence_sources: list[str] = Field(default_factory=list)


class ResearchResult(BaseModel):
    brief: BusinessBrief
    query_plan: ResearchQueryPlan | None = None
    statuses: list[SourceStatus] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    competitors: list[CompetitorProfile] = Field(default_factory=list)
    product_competitors: list[ProductCompetitor] = Field(default_factory=list)
    suppliers: list[SupplierCandidate] = Field(default_factory=list)
    sourcing_options: list[ProductSourcingOption] = Field(default_factory=list)
    gaps: list[MarketGap] = Field(default_factory=list)
    leads: list[Lead] = Field(default_factory=list)
    estimates: list[Estimate] = Field(default_factory=list)
    location_recommendations: list[LocationRecommendation] = Field(default_factory=list)
    rfq_draft: str = ""
    scores: ReportScores = Field(default_factory=ReportScores)
    metric_explanations: list[MetricExplanation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
