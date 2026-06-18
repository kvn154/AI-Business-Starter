from __future__ import annotations

from urllib.parse import quote_plus

from ai_business_starter.core.config import Settings


class GoogleSearchClient:
    def __init__(self, settings: Settings):
        self.settings = settings

    def search(self, query: str, max_results: int | None = None) -> list[dict[str, str]]:
        if not self.settings.enable_google_selenium:
            return []
        from selenium import webdriver
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import WebDriverWait

        options = webdriver.ChromeOptions()
        if self.settings.google_selenium_headless:
            options.add_argument("--headless=new")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--no-sandbox")
        options.add_argument("--window-size=1366,900")
        options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")

        limit = max_results or self.settings.google_search_max_results
        driver = webdriver.Chrome(options=options)
        try:
            search_url = f"https://www.google.com/search?q={quote_plus(query)}&num={limit}&hl=en&pws=0"
            driver.get(search_url)
            WebDriverWait(driver, self.settings.request_timeout_seconds).until(EC.presence_of_element_located((By.CSS_SELECTOR, "body")))
            return self._extract_results(driver, query, limit)
        finally:
            driver.quit()

    def manual_url(self, query: str) -> str:
        return f"https://www.google.com/search?q={quote_plus(query)}"

    def _extract_results(self, driver, query: str, limit: int) -> list[dict[str, str]]:
        from selenium.webdriver.common.by import By

        results: list[dict[str, str]] = []
        anchors = driver.find_elements(By.CSS_SELECTOR, "div#search a")
        seen: set[str] = set()
        for anchor in anchors:
            href = anchor.get_attribute("href") or ""
            if not is_usable_result_url(href) or href in seen:
                continue
            headings = anchor.find_elements(By.CSS_SELECTOR, "h3")
            if not headings:
                continue
            title = headings[0].text.strip()
            if not title:
                continue
            seen.add(href)
            results.append({"title": title, "url": href, "snippet": nearest_result_text(anchor, title), "query": query})
            if len(results) >= limit:
                break
        return results


def is_usable_result_url(url: str) -> bool:
    if not url or not url.startswith("http"):
        return False
    blocked = (
        "google.com/search",
        "google.com/preferences",
        "accounts.google.com",
        "support.google.com",
        "policies.google.com",
        "webcache.googleusercontent.com",
    )
    return not any(part in url for part in blocked)


def nearest_result_text(anchor, title: str) -> str:
    try:
        parent = anchor
        for _ in range(4):
            parent = parent.find_element("xpath", "..")
            text = " ".join(parent.text.split())
            if title in text and len(text) > len(title) + 20:
                return text.replace(title, "", 1).strip()[:500]
    except Exception:
        return ""
    return ""
