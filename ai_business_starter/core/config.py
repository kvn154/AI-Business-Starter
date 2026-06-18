from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.1-pro-preview"
    google_maps_api_key: str = ""
    spyfu_api_key: str = ""
    google_cse_api_key: str = ""
    google_cse_id: str = ""
    database_path: Path = ROOT_DIR / "ai_business_starter.sqlite3"
    output_dir: Path = ROOT_DIR / "ai_business_outputs"
    request_timeout_seconds: int = 20
    enable_google_selenium: bool = True
    google_selenium_headless: bool = True
    google_search_max_results: int = 5
    google_enrichment_limit: int = 4
    use_cached_marketplace_data: bool = True
    enable_helium10_browser: bool = False
    enable_live_scrapers: bool = False
    max_scraper_keywords: int = 3

    @property
    def has_google_places(self) -> bool:
        return bool(self.google_maps_api_key)

    @property
    def has_spyfu(self) -> bool:
        return bool(self.spyfu_api_key)

    @property
    def has_google_cse(self) -> bool:
        return bool(self.google_cse_api_key and self.google_cse_id)

def load_settings() -> Settings:
    load_dotenv(ROOT_DIR / ".env")
    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
    return Settings(
        gemini_api_key=gemini_key,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.1-pro-preview"),
        google_maps_api_key=os.getenv("GOOGLE_MAPS_API_KEY", ""),
        spyfu_api_key=os.getenv("SPYFU_API_KEY", ""),
        google_cse_api_key=os.getenv("GOOGLE_CSE_API_KEY", ""),
        google_cse_id=os.getenv("GOOGLE_CSE_ID", ""),
        database_path=Path(os.getenv("AI_BUSINESS_DB", ROOT_DIR / "ai_business_starter.sqlite3")),
        output_dir=Path(os.getenv("AI_BUSINESS_OUTPUT_DIR", ROOT_DIR / "ai_business_outputs")),
        request_timeout_seconds=int(os.getenv("AI_BUSINESS_TIMEOUT", "20")),
        enable_google_selenium=os.getenv("AI_BUSINESS_ENABLE_GOOGLE_SELENIUM", "1").lower() in {"1", "true", "yes"},
        google_selenium_headless=os.getenv("AI_BUSINESS_GOOGLE_HEADLESS", "1").lower() in {"1", "true", "yes"},
        google_search_max_results=int(os.getenv("AI_BUSINESS_GOOGLE_MAX_RESULTS", "5")),
        google_enrichment_limit=int(os.getenv("AI_BUSINESS_GOOGLE_ENRICHMENT_LIMIT", "4")),
        use_cached_marketplace_data=os.getenv("AI_BUSINESS_USE_CACHED_MARKETPLACE_DATA", "1").lower() in {"1", "true", "yes"},
        enable_helium10_browser=os.getenv("AI_BUSINESS_ENABLE_HELIUM10_BROWSER", "0").lower() in {"1", "true", "yes"},
        enable_live_scrapers=os.getenv("AI_BUSINESS_ENABLE_SCRAPERS", "0").lower() in {"1", "true", "yes"},
        max_scraper_keywords=int(os.getenv("AI_BUSINESS_MAX_SCRAPER_KEYWORDS", "3")),
    )
