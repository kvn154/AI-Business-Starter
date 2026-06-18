# AI Business Starter

AI Business Starter is a Dash web app that turns a plain-language business idea into a feasibility report. It researches competitors, local saturation, sourcing options, Amazon-style product signals, SpyFu SEO/PPC signals, Google search evidence, estimated sales, market gaps, risks, and a final go/no-go recommendation.

## Why This Matters

Everyone wants to start a business and be an entrepreneur. With all the business platforms available today, like Amazon and Shopify, it looks easier than ever to launch, yet only a few businesses succeed. A successful business requires product research, opportunity analysis, and marketing/SEO strategy. That information can be found only with proper search and enough knowledge, and that is where AI Business Starter comes in.

The idea is an AI analyst that helps you understand the market you want to enter in minutes: competitors, estimated sales, sourcing, who to approach for manufacturing, advertising spend, keywords, product gaps, local-store concentration, and whether the opportunity is worth starting.

## Example Report

Open the saved sample report here:

[docs/examples/example_report.html](docs/examples/example_report.html)

A Markdown version is also saved at [docs/examples/example_report.md](docs/examples/example_report.md).

## What The App Researches

- Competitor names, business websites, start-date evidence, marketplace links, and images when available.
- Sales indicators from Amazon data such as price, reviews, bought-past-month text, BSR, and Helium 10-style BSR validation notes.
- SpyFu budget, SEO keywords, paid keywords, ad signals, and competitor search strategy when a SpyFu key is configured.
- Google search evidence using Selenium so the AI can choose smarter Google queries for competitors, brand sales channels, demand, opportunity, and risks.
- Google Places data for physical stores, including competitor density, missing websites, review weaknesses, map concentration, and recommended areas to investigate.
- Manufacturer sourcing from Alibaba, Global Sources, Made-in-China, and Thomasnet-style supplier pages.
- Supplier low, median, and high unit-price ranges when visible, plus MOQ, OEM/ODM signals, certifications, trust signals, and RFQ outreach text.
- Clearly labeled opportunity, demand, competition, sourcing, and confidence metrics explaining where each metric comes from.

## Project Structure

```text
ai_business_starter/
  app/          Dash web app
  core/         settings, parser, query planner, research orchestration
  sources/      Google, Places, SpyFu, marketplaces, Helium 10, sourcing adapters
  analysis/     scoring, sales estimates, gaps, location strategy
  reports/      Markdown/HTML/PDF/CSV export generation
  storage/      SQLite job storage
Amazon_scraping/
  Scrapers/     optional Selenium scraper code used by product research
tests/          unit and scenario coverage
docs/examples/  sample report output
```

## Setup

1. Install Python 3.11 or 3.12.
2. Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

3. Install dependencies:

```powershell
pip install -r requirements.txt
```

4. Create your local environment file:

```powershell
Copy-Item .env.example .env
```

5. Add your keys to `.env`.
6. Run the app:

```powershell
python run_ai_business_starter.py
```

7. Open `http://127.0.0.1:8050`.

## Environment Variables

`GEMINI_API_KEY` is the Gemini API key used for AI query planning. The app defaults to `GEMINI_MODEL=gemini-3.1-pro-preview`.

`GOOGLE_MAPS_API_KEY` enables Google Places competitor density, physical-store research, websites, ratings, reviews, and map/location strategy.

`SPYFU_API_KEY` enables SEO/PPC competitor research, estimated ad budget signals, paid keywords, and organic keyword strategy.

`GOOGLE_CSE_API_KEY` and `GOOGLE_CSE_ID` are optional. The app primarily uses Selenium for Google search when `AI_BUSINESS_ENABLE_GOOGLE_SELENIUM=1`.

`AI_BUSINESS_DB` is the SQLite database path for job progress and saved report metadata. The example uses `data/ai_business_starter.sqlite3`; it is generated automatically.

`AI_BUSINESS_OUTPUT_DIR` is where generated reports and CSV exports are written. The example uses `reports/`.

`AI_BUSINESS_ENABLE_SCRAPERS=1` enables live Selenium marketplace scraping. Keep it off unless Chrome is installed and you are ready for scraper failures or blocks.

`AI_BUSINESS_ENABLE_HELIUM10_BROWSER=1` enables the browser-assisted Helium 10 workflow flag. The app does not log in for you or bypass paid tools.

## How To Get Keys

Gemini: go to Google AI Studio, create an API key, and paste it into `GEMINI_API_KEY`.

Google Maps/Places: create a Google Cloud project, enable Places API and related Maps services, create an API key, restrict it to the APIs you use, and paste it into `GOOGLE_MAPS_API_KEY`.

SpyFu: use a SpyFu account/API subscription, create or copy the API token from your account area, and paste it into `SPYFU_API_KEY`.

Google search with Selenium: no API key is required. Install Chrome. Selenium Manager can usually find or download the matching driver automatically.

Helium 10: use your own Helium 10 account manually for validation. The report prepares BSR and competitor signals so you can verify them in Helium 10/Xray/Sales Estimator.

## Reports And Exports

Each completed job exports a report folder containing Markdown, HTML, PDF when WeasyPrint is installed, and CSVs for competitors, product competitors, suppliers, leads, sourcing options, and evidence.

Install optional PDF support with:

```powershell
pip install weasyprint
```

The final report ends with the conclusion so the user sees the evidence first and the recommendation last.

## Testing

Run the test suite with:

```powershell
pytest
```

The tests cover prompt parsing, source normalization, competitor enrichment, location strategy, supplier pricing/scoring, marketplace sales estimates, and report generation.

## Notes

This app is advisory research, not procurement automation. It does not submit RFQs or contact suppliers automatically. Scrapers and search pages can change or block automation, so every unavailable source is marked clearly in the report instead of failing the whole job.
