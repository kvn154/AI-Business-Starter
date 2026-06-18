from __future__ import annotations

from ai_business_starter.core.config import Settings
from ai_business_starter.core.models import Confidence, EvidenceItem, ProductCompetitor, SourceState, SourceStatus
from ai_business_starter.sources.base import SourcePayload, skipped


class Helium10BsrSource:
    name = "Helium 10 BSR"

    def __init__(self, settings: Settings):
        self.settings = settings

    def collect(self, product_competitors: list[ProductCompetitor]) -> SourcePayload:
        if not product_competitors:
            return skipped(self.name, "No Amazon product competitors were available for BSR analysis.")

        bsr_products = [product for product in product_competitors if product.bsr]
        no_bsr_count = len(product_competitors) - len(bsr_products)
        evidence: list[EvidenceItem] = []

        if bsr_products:
            total_units = sum(product.estimated_monthly_units or 0 for product in bsr_products)
            total_revenue = sum(product.estimated_monthly_revenue or 0 for product in bsr_products)
            evidence.append(
                EvidenceItem(
                    source_name=self.name,
                    title="BSR-based competitor sales estimate",
                    summary=f"Estimated {total_units:,} monthly units and ${total_revenue:,.0f} monthly revenue across {len(bsr_products)} competitors with BSR data.",
                    confidence=Confidence.LOW,
                    data={"products_with_bsr": len(bsr_products), "products_without_bsr": no_bsr_count},
                )
            )
        else:
            evidence.append(
                EvidenceItem(
                    source_name=self.name,
                    title="BSR unavailable",
                    summary="No BSR values were found in the Amazon records. Use Amazon product-detail scraping or Helium 10's browser extension/page to capture BSR for stronger sales estimates.",
                    confidence=Confidence.LOW,
                    data={"products_without_bsr": no_bsr_count},
                )
            )

        if self.settings.enable_helium10_browser:
            evidence.append(self._browser_note())
            state = SourceState.PARTIAL
            message = "Generated BSR estimates and opened the browser-assisted Helium 10 workflow note."
        else:
            state = SourceState.PARTIAL if not bsr_products else SourceState.READY
            message = "Generated BSR-band estimates from available Amazon BSR values. Browser-assisted Helium 10 automation is disabled."

        return SourcePayload(
            status=SourceStatus(source=self.name, state=state, message=message, records=len(bsr_products)),
            evidence=evidence,
        )

    def _browser_note(self) -> EvidenceItem:
        return EvidenceItem(
            source_name=self.name,
            title="Helium 10 browser workflow",
            url="https://www.helium10.com/tools/sales-estimator/",
            summary="Helium 10 browser-assisted estimation is enabled. The app prepares product BSR values for validation in Helium 10's sales estimator, but does not submit paid-account or extension actions automatically.",
            confidence=Confidence.LOW,
            data={"workflow": "Use BSR values from product_competitors.csv in Helium 10 Sales Estimator/Xray for validation."},
        )
