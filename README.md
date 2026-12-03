# ESG-Filtered Pairs Trading: A Cointegration Stability Study

**Course:** Sustainability and ESG Data Analytics (Fall 2026) — Final Individual Report  
**Author:** Axel BAUER (411480091) — ESILV Paris / NTPU  
**Instructor:** Min-Yuh Day, Ph.D.  
**Keywords:** Pairs Trading, Statistical Arbitrage, Cointegration, ESG Screening, Quantitative Trading

---

## 1. Introduction & Research Question

Pairs trading relies on long-run cointegration between two same-sector equities, yet pairs frequently suffer sudden **cointegration breakdown** after firm-specific regulatory, environmental, or governance shocks.

> **Research Question:** *Do same-sector stock pairs with similar Sustainalytics ESG Risk scores exhibit (a) lower rolling cointegration breakdown rates and (b) superior risk-adjusted trading performance compared with ESG-distant pairs or pairs selected on price criteria alone?*

## 2. Literature Review Positioning

| Stream | Representative References | Gap Addressed |
| :--- | :--- | :--- |
| Distance & Cointegration Pairs | Gatev et al. (2006); Vidyamurthy (2004); Krauss (2017) | Price-only filters ignore asymmetric non-financial risk |
| Breakdown & Tail Risk | Do & Faff (2010); Clegg & Krauss (2018); Krink & Paterlini (2011) | No ESG risk similarity pre-filter tested against breaks |
| ESG Pricing & Co-Movement | Friede et al. (2015); Pástor et al. (2021); Berg et al. (2022) | Focused on directional portfolios rather than market-neutral pairs |

## 3. Research Method & Architecture

- **Universe (`data/esg_universe.csv`, `data/prices_cache.csv`):** 28 liquid S&P 500 equities across 4 sectors (`Utilities`, `Consumer Staples`, `Energy`, `Information Technology` — 84 intra-sector pairs) with Sustainalytics ESG Risk scores and daily adjusted close prices (2017–2025, 2,261 trading days).
- **Econometric Engine (`engine.py`):**
  - Engle-Granger two-step cointegration test + Johansen trace cross-check.
  - **252-day rolling cointegration breakdown rate** (stepped every 21 trading days; % of windows with `p >= 0.05`).
  - **Zero-lookahead causal z-score backtest:** trailing 252-day OLS hedge ratio (`shift(1)` 60-day z-score, entry `|z| > 2.0`, exit `|z| < 0.5`, 5 bps per leg).
  - Non-parametric two-sided Mann-Whitney U tests comparing **ESG-Close** vs. **ESG-Distant** groups.
- **Flask REST API & Dashboard (`app.py`, `templates/index.html`):** Single-page Chart.js pipeline UI + JSON endpoints + custom ESG CSV upload.

## 4. Empirical Prototype Results (2018–2025, 84 Pairs)

| Group | Pairs | Mean ESG Gap | Breakdown Rate | Mean Sharpe | Mean Max DD | Win Rate |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **ESG-Close** (`gap <= 6.75`) | 42 | 3.46 | **92.38%** | **+0.038** | **-26.3%** | **62.0%** |
| **ESG-Distant** (`gap > 6.75`) | 42 | 11.18 | 94.59% | -0.035 | -31.1% | 61.4% |
| **Price-Only** (`2018 p < 0.05`) | 7 | 5.94 | 87.56% | +0.098 | -20.2% | 62.8% |

- **Overall Breakdown Difference (MWU):** `U = 667.5`, `p = 0.0544` (Sharpe `p = 0.1782`).
- **Energy Sector Stability (MWU):** `92.45%` vs. `96.73%` breakdown rate, **`p = 0.0164`**.
- **Top Stability Pairs:** `DUK/AEP` (76.5% breakdown, Sharpe `+0.32`), `NEE/AWK` (76.5%), and `PG/WMT` (84.7%, Sharpe `+0.45`) all belong to the **ESG-Close** cohort.

## 5. Quickstart & Flask API

```bash
pip install -r requirements.txt
python test_engine.py
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

### REST API Endpoints

- `GET /` — Single-page analytical dashboard
- `GET /api/health` — Service health & loaded ticker count
- `GET /api/universe` — Current ESG universe & sector list
- `GET /api/compare?sector=All&start=2018-01-01&end=2025-12-31&window=252&entry_z=2.0&exit_z=0.5` — Group metrics, Mann-Whitney U tests & all pairs
- `GET /api/pair?ticker_a=DUK&ticker_b=AEP` — Rolling p-values, z-score & equity curve
- `POST /api/upload-esg` — Upload custom CSV (`ticker,company,sector,esg_risk`)
- `POST /api/reset-esg` — Restore default 28-stock universe

## 6. Deliverables & Repository Structure

- [Final Written Report (PDF)](report/411480091_Axel-BAUER_ESG-Pair-Trading_Final-Written-Report.pdf)
- [Final Individual Presentation Slides (PPTX)](report/411480091_Axel-BAUER_ESG-Pair-Trading_Final-Individual-Slides.pptx)
- [Midterm Presentation Slides (PPTX)](411480091_Axel-BAUER_Pair-Trading_midterm.pptx)
- `engine.py` — Quantitative cointegration, rolling stability & causal backtest module
- `app.py` & `templates/index.html` — Flask REST API & Chart.js dashboard
- `test_engine.py` — Unit & Flask API verification tests
- `data/` — Sustainalytics ESG universe (`esg_universe.csv`) & cached daily prices (`prices_cache.csv`)
- `report/generate_report_and_slides.py` & `report/figures/` — Reproducible report, slide & chart generator
- `assets/` — Midterm visual PNGs
