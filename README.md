# ESG-Filtered Pairs Trading: A Cointegration Stability Study

**Course:** Sustainability and ESG Data Analytics (Fall 2026) — Final Individual Report  
**Author:** Axel BAUER (411480091) — ESILV Paris / NTPU  
**Instructor:** Min-Yuh Day, Ph.D.  
**Keywords:** Pairs Trading, Statistical Arbitrage, Cointegration, ESG Screening, Quantitative Trading

---

## 1. Introduction & Research Question

Pairs trading relies on long-run price co-movement between two same-sector equities, yet pairs frequently suffer sudden **cointegration breakdown** after firm-specific regulatory, environmental, or governance shocks.

> **Research Question:** *Do same-sector stock pairs with similar Sustainalytics ESG Risk scores exhibit (a) more stable co-movement/cointegration over time and (b) better risk-adjusted trading performance than ESG-distant pairs or pairs selected on price criteria alone?*

## 2. Literature Review Positioning

| Stream | Representative References | Gap Addressed |
| :--- | :--- | :--- |
| Distance & Cointegration Pairs | Gatev et al. (2006); Vidyamurthy (2004); Krauss (2017) | Price-only filters ignore asymmetric non-financial risk |
| Breakdown & Tail Risk | Do & Faff (2010); Clegg & Krauss (2018); Krink & Paterlini (2011) | No ESG risk similarity pre-filter tested against breaks |
| ESG Pricing & Co-Movement | Friede et al. (2015); Pástor et al. (2021); Berg et al. (2022) | Focused on directional portfolios rather than market-neutral pairs |

## 3. Research Method & Simple Statistical Pipeline

- **Universe (`data/esg_universe.csv`, `data/prices_cache.csv`):** 28 liquid S&P 500 equities across 4 sectors (`Utilities`, `Consumer Staples`, `Energy`, `Information Technology` — 84 intra-sector pairs) with Sustainalytics ESG Risk scores and daily adjusted close prices (`2017-01-03` to `2026-12-02`, 2,493 trading days).
- **Simple Statistical Engine (`engine.py`):**
  - **Daily Return Correlation (`corr`) & Engle-Granger Test (`eg_pvalue`):** measures linear co-movement and log-price cointegration.
  - **Rolling Correlation Breakdown Rate (`breakdown_rate`):** trailing 252-day return correlation sampled every 21 days; proportion of windows where rolling correlation drops below `0.50`.
  - **Zero-Lookahead Causal Z-Score + Breakdown Guard:** trailing 252-day OLS hedge ratio, `shift(1)` 60-day z-score (`entry |z| > 2.0`, `exit |z| < 0.5`, 5 bps/leg), automatically staying flat (cash) during breakdown windows (`corr < 0.50`).
  - **Winning-Pairs Filter (`pair_filter`):** isolate all pairs (`all`), positive-return pairs (`winners`: `total_return > 0`), or `Rentable` pairs (`Sharpe >= 0.30`) and compare **ESG-Close** vs. **ESG-Distant** via **Welch's t-test** and **Pearson `r`**.
- **Flask REST API & Dashboard (`app.py`, `templates/index.html`):** Single-page Chart.js dashboard + JSON endpoints + custom ESG CSV upload.

## 4. Empirical Results (2018–2026, 84 Pairs & 38 Winning Pairs)

| Group | Pairs | Mean ESG Gap | Mean Corr | Breakdown Rate | Total Return | Mean Sharpe | Max DD |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **ESG-Close (All)** (`gap <= 6.75`) | 42 | 3.46 | **0.628** | **26.3%** | **+2.56%** | **+0.038** | **-20.3%** |
| **ESG-Distant (All)** (`gap > 6.75`) | 42 | 11.18 | 0.572 | 34.5% | -6.00% | -0.074 | -24.3% |
| **Price-Only** (`2018 p < 0.05`) | 8 | 5.14 | 0.705 | 10.4% | -0.28% | +0.040 | -18.7% |
| **ESG-Close (Winners > 0%)** | 21 | 3.08 | **0.655** | **20.1%** | **+18.78%** | **+0.261** | **-16.5%** |
| **ESG-Distant (Winners > 0%)** | 17 | 10.99 | 0.544 | 37.3% | +12.45% | +0.226 | -18.6% |

- **Statistically Significant Sector Breakdown Reduction (`Welch p < 0.05` in 3/4 sectors):** Energy (`0.9%` vs. `6.7%`, `p = 0.0042`), Consumer Staples (`46.1%` vs. `91.5%`, `p = 0.0053`), Information Technology (`37.2%` vs. `51.9%`, `p = 0.0402`).
- **Winning Pairs Breakdown Correlation:** `Pearson r = +0.334` (`p = 0.0405`) — ESG-Close winners break down nearly half as often (`20.1%` vs. `37.3%`) while earning `+18.78%` vs. `+12.45%`.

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
- `GET /api/compare?sector=All&pair_filter=winners&start=2018-01-01&window=252&entry_z=2.0&exit_z=0.5` — Group stats, Welch t-test, Pearson `r`, `hypothesis_verdict` & pairs
- `GET /api/pair?ticker_a=DUK&ticker_b=AEP` — Rolling correlations, z-score & equity curve
- `POST /api/upload-esg` — Upload custom CSV (`ticker,company,sector,esg_risk`)
- `POST /api/reset-esg` — Restore default 28-stock universe

## 6. Deliverables & Repository Structure

- [Final Written Report (PDF)](report/411480091_Axel-BAUER_ESG-Pair-Trading_Final-Written-Report.pdf)
- [Final Individual Presentation Slides (PPTX)](report/411480091_Axel-BAUER_ESG-Pair-Trading_Final-Individual-Slides.pptx)
- [Midterm Presentation Slides (PPTX)](411480091_Axel-BAUER_Pair-Trading_midterm.pptx)
- `engine.py` — Simple statistical cointegration, rolling correlation guard & causal backtest engine
- `app.py` & `templates/index.html` — Flask REST API & Chart.js dashboard
- `test_engine.py` — Unit & Flask API verification tests
- `data/` — Sustainalytics ESG universe (`esg_universe.csv`) & cached daily prices (`prices_cache.csv`)
- `report/generate_report_and_slides.py` & `report/figures/` — Reproducible report, slide & chart generator
- `assets/` — Midterm visual PNGs
