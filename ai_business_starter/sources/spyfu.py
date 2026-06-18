from __future__ import annotations

from urllib.parse import urlencode

import requests

from ai_business_starter.core.config import Settings
from ai_business_starter.core.models import CompetitorProfile, Confidence, EvidenceItem, SourceState, SourceStatus
from ai_business_starter.sources.base import SourcePayload, errored, skipped


class SpyFuSource:
    name = "SpyFu"
    base_url = "https://api.spyfu.com/apis"

    def __init__(self, settings: Settings):
        self.settings = settings

    def collect(self, seed_domains: list[str], country_code: str = "US") -> SourcePayload:
        if not self.settings.spyfu_api_key:
            return skipped(self.name, "SPYFU_API_KEY is not configured.")
        domains = [domain for domain in seed_domains if domain][:5]
        if not domains:
            return skipped(self.name, "No competitor domains were available for SpyFu lookup.")

        evidence: list[EvidenceItem] = []
        competitors: list[CompetitorProfile] = []
        try:
            for domain in domains:
                stats = self._get("/domain_stats_api/v2/getAllDomainStats", {"domain": domain, "countryCode": country_code})
                evidence.append(
                    EvidenceItem(
                        source_name=self.name,
                        title=f"SpyFu domain stats: {domain}",
                        summary=_domain_stats_summary(domain, stats),
                        confidence=Confidence.MEDIUM,
                        data={"domain": domain, "raw": stats},
                    )
                )

                ppc_competitors = self._get(
                    "/competitors_api/v2/ppc/getTopCompetitors",
                    {"domain": domain, "countryCode": country_code, "pageSize": 10, "startingRow": 1},
                )
                competitors.extend(_parse_spyfu_competitors(ppc_competitors, domain))
                evidence.append(
                    EvidenceItem(
                        source_name=self.name,
                        title=f"SpyFu PPC competitors: {domain}",
                        summary=_ppc_competitor_summary(domain, ppc_competitors),
                        confidence=Confidence.MEDIUM,
                        data={"domain": domain, "raw": ppc_competitors},
                    )
                )

            if len(domains) >= 2:
                kombat = self._get(
                    "/keyword_api/v2/kombat/getCompetingPpcKeywords",
                    {
                        "includeDomainsCsv": ",".join(domains[:3]),
                        "isIntersection": "false",
                        "countryCode": country_code,
                        "pageSize": 25,
                        "startingRow": 1,
                    },
                )
                evidence.append(
                    EvidenceItem(
                        source_name=self.name,
                        title="SpyFu keyword gap data",
                        summary="Collected paid keyword overlap and gap data for available competitor domains.",
                        confidence=Confidence.MEDIUM,
                        data={"domains": domains[:3], "raw": kombat},
                    )
                )

            return SourcePayload(
                status=SourceStatus(source=self.name, state=SourceState.READY, records=len(evidence) + len(competitors)),
                evidence=evidence,
                competitors=competitors,
            )
        except Exception as exc:
            return errored(self.name, f"SpyFu collection failed: {exc}")

    def _get(self, path: str, params: dict) -> dict | list:
        url = f"{self.base_url}{path}?{urlencode(params)}"
        response = requests.get(
            url,
            headers={"Authorization": f"Bearer {self.settings.spyfu_api_key}"},
            timeout=self.settings.request_timeout_seconds,
        )
        response.raise_for_status()
        return response.json()


def _parse_spyfu_competitors(raw: dict | list, source_domain: str) -> list[CompetitorProfile]:
    rows = raw
    if isinstance(raw, dict):
        rows = raw.get("results") or raw.get("data") or raw.get("items") or []
    if not isinstance(rows, list):
        return []

    competitors: list[CompetitorProfile] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        domain = row.get("domain") or row.get("Domain") or row.get("competitorDomain")
        if not domain:
            continue
        competitors.append(
            CompetitorProfile(
                name=domain,
                domain=domain,
                website=f"https://{domain}",
                ppc_keywords=_safe_int(row.get("CommonTerms") or row.get("commonTerms") or row.get("paidKeywords")),
                estimated_ad_budget=_safe_float(row.get("MonthlyBudget") or row.get("monthlyBudget") or row.get("Budget")),
                seo_monthly_clicks=_safe_float(row.get("SeoClicks") or row.get("seoClicks") or row.get("OrganicClicks") or row.get("organicClicks")),
                source="SpyFu",
                confidence=Confidence.MEDIUM,
                evidence_urls=[f"https://www.spyfu.com/overview/domain?query={domain}", f"https://www.spyfu.com/overview/domain?query={source_domain}"],
            )
        )
    return competitors


def _safe_float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_int(value) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _domain_stats_summary(domain: str, raw: dict | list) -> str:
    fields = _numeric_fields(raw)
    pieces = []
    for label, names in {
        "SEO clicks": ["seoClicks", "SeoClicks", "organicClicks", "OrganicClicks"],
        "organic keywords": ["organicKeywords", "OrganicKeywords", "seoKeywords", "SeoKeywords"],
        "paid keywords": ["paidKeywords", "PaidKeywords", "ppcKeywords", "PpcKeywords"],
        "ad budget": ["monthlyBudget", "MonthlyBudget", "adBudget", "AdBudget", "Budget"],
    }.items():
        value = _first_numeric(fields, names)
        if value is not None:
            pieces.append(f"{label}: {value:,.0f}")
    suffix = "; ".join(pieces) if pieces else "raw SEO/PPC history collected"
    return f"Collected SpyFu domain stats for {domain} ({suffix})."


def _ppc_competitor_summary(domain: str, raw: dict | list) -> str:
    if isinstance(raw, dict):
        rows = raw.get("results") or raw.get("data") or raw.get("items") or []
    else:
        rows = raw
    count = len(rows) if isinstance(rows, list) else 0
    return f"Collected {count} paid-search competitors for {domain}, including keyword-overlap and budget fields where available."


def _numeric_fields(raw) -> dict[str, float]:
    fields: dict[str, float] = {}
    if isinstance(raw, dict):
        for key, value in raw.items():
            if isinstance(value, (int, float)):
                fields[str(key)] = float(value)
            elif isinstance(value, dict):
                fields.update(_numeric_fields(value))
            elif isinstance(value, list) and value:
                fields.update(_numeric_fields(value[0]))
    elif isinstance(raw, list) and raw:
        fields.update(_numeric_fields(raw[0]))
    return fields


def _first_numeric(fields: dict[str, float], names: list[str]) -> float | None:
    for name in names:
        if name in fields:
            return fields[name]
    lower = {key.lower(): value for key, value in fields.items()}
    for name in names:
        if name.lower() in lower:
            return lower[name.lower()]
    return None
