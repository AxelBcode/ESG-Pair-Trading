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
  - **Daily Return Correlation (`corr`):** Pearson correlation of daily returns between stock A and stock B.
  - **Engle-Granger Test (1-lag ADF) & Breakdown Rate:** 252-day rolling window stepped every 42 trading days; `breakdown_rate` = proportion of windows with `p >= 0.05`.
  - **Zero-Lookahead Causal Z-Score Backtest:** trailing 252-day OLS hedge ratio, `shift(1)` 60-day z-score (`entry |z| > 2.0`, `exit |z| < 0.5`, 5 bps/leg), reporting `total_return`, `sharpe`, `max_drawdown`, `win_rate`, and a clear `verdict` (`Rentable` / `Marginal` / `Non rentable`).
  - **Hypothesis Tests (`hypothesis_verdict`):** Two-sided **Welch's t-test** comparing **ESG-Close** vs. **ESG-Distant** means, plus linear **Pearson correlation (`r`)** between ESG gap and stability/performance.
- **Flask REST API & Dashboard (`app.py`, `templates/index.html`):** Single-page Chart.js dashboard + JSON endpoints + custom ESG CSV upload.

## 4. Empirical Results (2018–2026, 84 Pairs)

| Group | Pairs | Mean ESG Gap | Mean Corr | Breakdown Rate | Mean Total Return | Mean Sharpe | Max DD |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **ESG-Close** (`gap <= 6.75`) | 42 | 3.46 | **0.628** | **93.49%** | -5.4% | **-0.016** | **-31.2%** |
| **ESG-Distant** (`gap > 6.75`) | 42 | 11.18 | 0.572 | 94.75% | -10.1% | -0.060 | -34.3% |
| **Price-Only** (`2018 p < 0.05`) | 8 | 5.14 | 0.705 | 88.52% | -4.2% | -0.006 | -26.5% |

- **Welch t-test (ESG-Close vs. ESG-Distant):** Breakdown Rate `t = -1.15`, `p = 0.2517` | Sharpe `t = +0.77`, `p = 0.4407`.
- **Pearson `r` (ESG Gap vs. Metric):** Breakdown `r = +0.173` (`p = 0.1157`) | Sharpe `r = -0.108` (`p = 0.3278`).
- **Sector Highlight (`Utilities`):** ESG-Close is net profitable (`Sharpe = +0.047`, `Total Return = +1.2%`) while ESG-Distant loses money (`Sharpe = -0.058`, `Total Return = -5.8%`).
- **Overall Verdict:** **Partially confirmed** — consistent directional improvement across correlation, breakdown rate, Sharpe, and drawdown, though pooled differences remain statistically directional at `n = 84`.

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
- `GET /api/compare?sector=All&start=2018-01-01&window=252&entry_z=2.0&exit_z=0.5` — Group stats, Welch t-test, Pearson `r`, `hypothesis_verdict` & pairs
- `GET /api/pair?ticker_a=DUK&ticker_b=AEP` — Rolling p-values, z-score & equity curve
- `POST /api/upload-esg` — Upload custom CSV (`ticker,company,sector,esg_risk`)
- `POST /api/reset-esg` — Restore default 28-stock universe

## 6. Deliverables & Repository Structure

- [Final Written Report (PDF)](report/411480091_Axel-BAUER_ESG-Pair-Trading_Final-Written-Report.pdf)
- [Final Individual Presentation Slides (PPTX)](report/411480091_Axel-BAUER_ESG-Pair-Trading_Final-Individual-Slides.pptx)
- [Midterm Presentation Slides (PPTX)](411480091_Axel-BAUER_Pair-Trading_midterm.pptx)
- `engine.py` — Simple statistical cointegration, correlation & causal backtest engine
- `app.py` & `templates/index.html` — Flask REST API & Chart.js dashboard
- `test_engine.py` — Unit & Flask API verification tests
- `data/` — Sustainalytics ESG universe (`esg_universe.csv`) & cached daily prices (`prices_cache.csv`)
- `report/generate_report_and_slides.py` & `report/figures/` — Reproducible report, slide & chart generator
- `assets/` — Midterm visual PNGs
