from ai_business_starter.core.config import Settings
from ai_business_starter.core.parser import parse_business_prompt
from ai_business_starter.sources.media_search import MediaSearchSource


def test_media_search_falls_back_to_manual_urls_when_selenium_disabled():
    brief = parse_business_prompt("start a custom water bottle brand")
    settings = Settings(enable_google_selenium=False)

    payload = MediaSearchSource(settings).collect(brief)

    assert payload.status.state.value == "partial"
    assert payload.evidence
    assert payload.evidence[0].url.startswith("https://www.google.com/search")
    assert payload.evidence[0].data["provider"] == "manual_google_url"
