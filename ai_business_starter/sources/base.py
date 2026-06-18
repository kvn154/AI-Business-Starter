from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from ai_business_starter.core.models import (
    CompetitorProfile,
    EvidenceItem,
    Lead,
    ProductCompetitor,
    SourceState,
    SourceStatus,
    SupplierCandidate,
)


@dataclass
class SourcePayload:
    status: SourceStatus
    evidence: list[EvidenceItem] = field(default_factory=list)
    competitors: list[CompetitorProfile] = field(default_factory=list)
    product_competitors: list[ProductCompetitor] = field(default_factory=list)
    suppliers: list[SupplierCandidate] = field(default_factory=list)
    leads: list[Lead] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class SourceAdapter(Protocol):
    name: str

    def collect(self, *args, **kwargs) -> SourcePayload:
        ...


def skipped(source: str, message: str) -> SourcePayload:
    return SourcePayload(status=SourceStatus(source=source, state=SourceState.SKIPPED, message=message))


def errored(source: str, message: str) -> SourcePayload:
    return SourcePayload(status=SourceStatus(source=source, state=SourceState.ERROR, message=message))
