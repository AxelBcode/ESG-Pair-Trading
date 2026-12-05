"""Simple statistical engine for ESG-filtered pairs trading and cointegration stability."""

from __future__ import annotations

import datetime as dt
import io
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests
from scipy.stats import pearsonr, ttest_ind
from statsmodels.tsa.stattools import coint

REQUIRED_COLUMNS = {"ticker", "company", "sector", "esg_risk"}


def parse_esg_csv(source: str | Path | io.IOBase) -> pd.DataFrame:
    """Read and validate an ESG universe CSV file, path, or stream."""
    if isinstance(source, (str, Path)):
        text_or_path: Any = Path(source)
        if not text_or_path.exists() and "\n" in str(source):
            text_or_path = io.StringIO(str(source))
        df = pd.read_csv(text_or_path)
    else:
        df = pd.read_csv(source)

    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    out = df[["ticker", "company", "sector", "esg_risk"]].copy()
    out["ticker"] = out["ticker"].astype(str).str.strip().str.upper()
    out["company"] = out["company"].astype(str).str.strip()
    out["sector"] = out["sector"].astype(str).str.strip()
    out["esg_risk"] = pd.to_numeric(out["esg_risk"], errors="coerce")
    out = out.dropna(subset=["ticker", "sector", "esg_risk"])
    out = out[(out["ticker"] != "") & (out["sector"] != "")]
    out = out.drop_duplicates(subset=["ticker"]).reset_index(drop=True)
    if out.empty:
        raise ValueError("ESG dataset contains no valid rows.")
    return out


def load_universe(csv_path: str | Path = "data/esg_universe.csv") -> pd.DataFrame:
    """Load the ESG stock universe from CSV."""
    return parse_esg_csv(csv_path)


def _fetch_yahoo_chart(tickers: list[str], start: str, end: str) -> pd.DataFrame:
    """Fetch daily adjusted close prices via Yahoo Finance v8 chart API."""
    try:
        import truststore
        truststore.inject_into_ssl()
    except Exception:
        pass
    p1 = int(pd.to_datetime(start).timestamp())
    p2 = int(pd.to_datetime(end).timestamp()) + 86400
    series = {}
    headers = {"User-Agent": "Mozilla/5.0"}
    for t in tickers:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1={p1}&period2={p2}&interval=1d&events=div%2Csplits"
        r = requests.get(url, headers=headers, timeout=15)
        r.raise_for_status()
        res = r.json()["chart"]["result"][0]
        ts = res["timestamp"]
        adj = res["indicators"].get("adjclose", [{}])[0].get("adjclose") or res["indicators"]["quote"][0]["close"]
        dates = pd.to_datetime(ts, unit="s").tz_localize("UTC").tz_convert("America/New_York").strftime("%Y-%m-%d")
        s = pd.Series(adj, index=pd.to_datetime(dates), name=t)
        series[t] = s[~s.index.duplicated(keep="last")]
    return pd.DataFrame(series).sort_index()


def load_prices(
    tickers: list[str],
    start: str = "2018-01-01",
    end: str | None = None,
    cache_path: str | Path = "data/prices_cache.csv",
    allow_download: bool = True,
) -> pd.DataFrame:
    """Load adjusted close prices from local CSV cache, refreshing missing or stale tickers."""
    end = end or dt.date.today().strftime("%Y-%m-%d")
    tickers = [t.strip().upper() for t in tickers if t.strip()]
    cache_file = Path(cache_path)
    df = pd.DataFrame()

    if cache_file.exists():
        df = pd.read_csv(cache_file, index_col=0, parse_dates=True)
        df.columns = [str(c).strip().upper() for c in df.columns]
        df = df.sort_index()

    missing = [t for t in tickers if t not in df.columns]
    target_end = min(pd.to_datetime(end), pd.Timestamp(dt.date.today()))
    stale = df.empty or (df.index.max() < target_end - pd.Timedelta(days=4))
    to_fetch = list(dict.fromkeys(tickers if stale else missing))

    if to_fetch and allow_download:
        dl_start = min(start, "2017-01-01")
        fetched = _fetch_yahoo_chart(to_fetch, dl_start, end)
        if not fetched.empty:
            df = fetched if df.empty else fetched.combine_first(df)
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            df.index.name = "Date"
            df.to_csv(cache_file)

    available = [t for t in tickers if t in df.columns]
    if not available:
        return pd.DataFrame()

    sub = df.loc[(df.index >= pd.to_datetime(start)) & (df.index <= pd.to_datetime(end)), available].copy()
    sub = sub.ffill(limit=5)
    valid_cols = [c for c in sub.columns if sub[c].isna().mean() <= 0.20]
    return sub[valid_cols].dropna(how="all")


def _ols_params(y: np.ndarray, x: np.ndarray) -> tuple[float, float]:
    """Fast OLS slope and intercept for y = alpha + beta * x."""
    mx = x.mean()
    my = y.mean()
    dx = x - mx
    denom = float(np.dot(dx, dx))
    beta = float(np.dot(dx, y - my) / denom) if denom > 1e-12 else 1.0
    alpha = float(my - beta * mx)
    return alpha, beta


def _safe_coint_pvalue(y: np.ndarray, x: np.ndarray) -> float:
    """Fast 1-lag Engle-Granger cointegration p-value with fallback on degenerate series."""
    try:
        # ponytail: fixed maxlag=1 skips slow AIC lag selection; 10x faster rolling loops
        _, pval, _ = coint(y, x, maxlag=1, autolag=None)
        return 1.0 if np.isnan(pval) else float(pval)
    except Exception:
        return 1.0


def analyze_pair(
    prices_a: pd.Series,
    prices_b: pd.Series,
    window: int = 252,
    step: int = 21,
    z_window: int = 60,
    entry_z: float = 2.0,
    exit_z: float = 0.5,
    min_corr: float = 0.50,
    cost_bps: float = 5.0,
) -> dict[str, Any]:
    """Run return correlation, Engle-Granger check, rolling breakdown guard, and causal z-score backtest."""
    aligned = pd.concat([prices_a.rename("a"), prices_b.rename("b")], axis=1).dropna()
    aligned = aligned[(aligned["a"] > 0) & (aligned["b"] > 0)]
    if len(aligned) < max(window + z_window + 5, 120):
        raise ValueError(f"Insufficient overlapping observations ({len(aligned)}) for window={window}.")

    dates = aligned.index
    pa = aligned["a"].to_numpy(dtype=float)
    pb = aligned["b"].to_numpy(dtype=float)
    la, lb = np.log(pa), np.log(pb)
    n = len(aligned)

    ret_a = np.zeros(n)
    ret_b = np.zeros(n)
    ret_a[1:] = pa[1:] / pa[:-1] - 1.0
    ret_b[1:] = pb[1:] / pb[:-1] - 1.0

    def _safe_corr(x: np.ndarray, y: np.ndarray) -> float:
        if len(x) < 2 or np.std(x) < 1e-12 or np.std(y) < 1e-12:
            return 0.0
        val = float(np.corrcoef(x, y)[0, 1])
        return 0.0 if np.isnan(val) else val

    corr = _safe_corr(ret_a[1:], ret_b[1:])
    eg_pvalue = _safe_coint_pvalue(la, lb)
    form_eg_pvalue = _safe_coint_pvalue(la[:window], lb[:window])
    _, beta_full = _ols_params(la, lb)

    # Causal rolling OLS hedge ratio + rolling return correlation (strictly past [t-window : t])
    alphas = np.full(n, np.nan)
    betas = np.full(n, np.nan)
    r_corr = np.full(n, np.nan)
    last_alpha, last_beta = _ols_params(la[:window], lb[:window])
    last_rcorr = _safe_corr(ret_a[1:window], ret_b[1:window])
    rolling_dates, rolling_corrs = [], []

    for t in range(window, n):
        if (t - window) % step == 0:
            last_alpha, last_beta = _ols_params(la[t - window : t], lb[t - window : t])
            last_rcorr = _safe_corr(ret_a[t - window + 1 : t], ret_b[t - window + 1 : t])
            rolling_dates.append(dates[t].strftime("%Y-%m-%d"))
            rolling_corrs.append(round(last_rcorr, 4))
        alphas[t], betas[t], r_corr[t] = last_alpha, last_beta, last_rcorr

    breakdown_rate = float(np.mean(np.asarray(rolling_corrs) < min_corr)) if rolling_corrs else 0.0

    spread = la - (alphas + betas * lb)
    spread_s = pd.Series(spread, index=dates)
    roll_mean = spread_s.rolling(z_window, min_periods=max(20, z_window // 2)).mean().shift(1)
    roll_std = spread_s.rolling(z_window, min_periods=max(20, z_window // 2)).std().shift(1)
    zscore = ((spread_s - roll_mean) / roll_std.replace(0.0, np.nan)).to_numpy(dtype=float)

    positions = np.zeros(n)
    strat_ret = np.zeros(n)
    trade_returns = []
    cur_pos, trade_cum = 0, 1.0
    cost_rate = (cost_bps / 10000.0) * 2.0

    for t in range(window, n):
        if cur_pos != 0 and not np.isnan(betas[t - 1]):
            b_prev = betas[t - 1]
            pair_r = cur_pos * (ret_a[t] - b_prev * ret_b[t]) / (1.0 + abs(b_prev))
            strat_ret[t] += pair_r
            trade_cum *= 1.0 + pair_r

        z = zscore[t]
        new_pos = cur_pos
        if r_corr[t] < min_corr:
            new_pos = 0
        elif not np.isnan(z):
            if cur_pos == 0:
                new_pos = -1 if z > entry_z else (1 if z < -entry_z else 0)
            elif abs(z) < exit_z:
                new_pos = 0

        if new_pos != cur_pos:
            tc = abs(new_pos - cur_pos) * cost_rate
            strat_ret[t] -= tc
            if cur_pos != 0:
                trade_returns.append(trade_cum * (1.0 - tc) - 1.0)
                trade_cum = 1.0
            else:
                trade_cum = 1.0 - tc

        cur_pos = new_pos
        positions[t] = cur_pos

    active_ret = strat_ret[window:]
    equity = np.cumprod(1.0 + strat_ret)
    active_eq = equity[window:] / equity[window - 1] if window > 0 else equity
    max_drawdown = float(np.min(active_eq / np.maximum.accumulate(active_eq) - 1.0))

    std_r = float(np.std(active_ret, ddof=1)) if len(active_ret) > 1 else 0.0
    sharpe = float(np.sqrt(252.0) * np.mean(active_ret) / std_r) if std_r > 1e-12 else 0.0
    total_return = float(active_eq[-1] - 1.0)
    num_trades = len(trade_returns)
    win_rate = float(np.mean([r > 0 for r in trade_returns])) if num_trades > 0 else 0.0

    valid_idx = np.where(~np.isnan(zscore))[0]
    start_chart = int(valid_idx[0]) if len(valid_idx) > 0 else window

    def _clean(arr: np.ndarray) -> list[float | None]:
        return [None if np.isnan(v) else round(float(v), 4) for v in arr[start_chart:]]

    return {
        "summary": {
            "observations": n,
            "trading_days": int(n - window),
            "beta": round(beta_full, 4),
            "corr": round(corr, 4),
            "eg_pvalue": round(eg_pvalue, 4),
            "formation_eg_pvalue": round(form_eg_pvalue, 4),
            "breakdown_rate": round(breakdown_rate, 4),
            "total_return": round(total_return, 4),
            "sharpe": round(sharpe, 4),
            "max_drawdown": round(max_drawdown, 4),
            "win_rate": round(win_rate, 4),
            "num_trades": int(num_trades),
            "verdict": "Rentable" if (sharpe >= 0.30 and total_return > 0) else ("Marginal" if total_return > 0 else "Non rentable"),
        },
        "rolling": {"dates": rolling_dates, "correlations": rolling_corrs, "threshold": min_corr},
        "series": {
            "dates": [d.strftime("%Y-%m-%d") for d in dates[start_chart:]],
            "spread": _clean(spread),
            "zscore": _clean(zscore),
            "equity": [round(float(v), 4) for v in (equity[start_chart:] / equity[start_chart])],
            "position": [int(v) for v in positions[start_chart:]],
        },
    }


def _aggregate_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute simple mean and median summary statistics across a group of pairs."""
    if not rows:
        return {
            "count": 0,
            "mean_esg_gap": None,
            "mean_corr": None,
            "mean_breakdown_rate": None,
            "median_breakdown_rate": None,
            "mean_total_return": None,
            "mean_sharpe": None,
            "median_sharpe": None,
            "mean_max_drawdown": None,
            "mean_win_rate": None,
            "verdict": None,
        }
    br = [r["breakdown_rate"] for r in rows]
    sh = [r["sharpe"] for r in rows]
    mean_sh = float(np.mean(sh))
    mean_tr = float(np.mean([r["total_return"] for r in rows]))
    return {
        "count": len(rows),
        "mean_esg_gap": round(float(np.mean([r["esg_gap"] for r in rows])), 2),
        "mean_corr": round(float(np.mean([r["corr"] for r in rows])), 4),
        "mean_breakdown_rate": round(float(np.mean(br)), 4),
        "median_breakdown_rate": round(float(np.median(br)), 4),
        "mean_total_return": round(mean_tr, 4),
        "mean_sharpe": round(mean_sh, 4),
        "median_sharpe": round(float(np.median(sh)), 4),
        "mean_max_drawdown": round(float(np.mean([r["max_drawdown"] for r in rows])), 4),
        "mean_win_rate": round(float(np.mean([r["win_rate"] for r in rows])), 4),
        "verdict": "Rentable" if (mean_sh > 0 and mean_tr > 0) else "Non rentable",
    }


def _welch_ttest(a_vals: list[float], b_vals: list[float]) -> dict[str, float | None]:
    """Two-sided Welch t-test comparing two group means."""
    if len(a_vals) < 2 or len(b_vals) < 2:
        return {"t_stat": None, "p_value": None}
    t_stat, pval = ttest_ind(a_vals, b_vals, equal_var=False)
    if np.isnan(t_stat) or np.isnan(pval):
        return {"t_stat": None, "p_value": None}
    return {"t_stat": round(float(t_stat), 4), "p_value": round(float(pval), 4)}


def _pearson_corr(x: list[float], y: list[float]) -> dict[str, float | None]:
    """Linear Pearson correlation between ESG gap and a pair metric."""
    if len(x) < 4 or np.std(x) == 0 or np.std(y) == 0:
        return {"r": None, "p_value": None}
    r_val, pval = pearsonr(x, y)
    return {"r": round(float(r_val), 4), "p_value": round(float(pval), 4)}


def _evaluate_problematic(
    pair_rows: list[dict[str, Any]],
    groups: dict[str, dict[str, Any]],
    stats_tests: dict[str, Any],
) -> dict[str, Any]:
    """Summarize H1 (stability) and H2 (performance) with Welch t-test and Pearson r."""
    gc, gd = groups["esg_close"], groups["esg_distant"]
    gaps = [r["esg_gap"] for r in pair_rows]
    pr_br = _pearson_corr(gaps, [r["breakdown_rate"] for r in pair_rows])
    pr_sh = _pearson_corr(gaps, [r["sharpe"] for r in pair_rows])

    d_br = (gc["mean_breakdown_rate"] - gd["mean_breakdown_rate"]) if (gc["count"] and gd["count"]) else None
    p_br = stats_tests["breakdown_rate_ttest"]["p_value"]
    if d_br is None:
        h1_status, h1_ok = "Données insuffisantes", False
    elif d_br < 0 and p_br is not None and p_br < 0.05:
        h1_status, h1_ok = "Validée (p < 0.05)", True
    elif d_br < 0 and p_br is not None and p_br < 0.10:
        h1_status, h1_ok = "Tendance positive (p < 0.10)", True
    elif d_br < 0:
        h1_status, h1_ok = "Directionnelle (non signif.)", False
    else:
        h1_status, h1_ok = "Non validée", False

    d_sh = (gc["mean_sharpe"] - gd["mean_sharpe"]) if (gc["count"] and gd["count"]) else None
    d_mdd = (gc["mean_max_drawdown"] - gd["mean_max_drawdown"]) if (gc["count"] and gd["count"]) else None
    p_sh = stats_tests["sharpe_ttest"]["p_value"]
    if d_sh is None:
        h2_status, h2_ok = "Données insuffisantes", False
    elif d_sh > 0 and p_sh is not None and p_sh < 0.05:
        h2_status, h2_ok = "Validée (p < 0.05)", True
    elif d_sh > 0 and p_sh is not None and p_sh <= 0.10:
        h2_status, h2_ok = "Tendance positive (p <= 0.10)", True
    elif d_sh > 0:
        h2_status, h2_ok = "Directionnelle (non signif.)", False
    else:
        h2_status, h2_ok = "Non validée", False

    if h1_ok and h2_ok:
        overall = "Confirmée"
    elif h1_ok or (d_br is not None and d_br < 0 and d_sh is not None and d_sh > 0):
        overall = "Partiellement confirmée"
    else:
        overall = "Non confirmée"

    return {
        "overall": overall,
        "h1_stability": {
            "status": h1_status,
            "passed": h1_ok,
            "delta_breakdown_rate": round(d_br, 4) if d_br is not None else None,
            "ttest_p": p_br,
            "pearson_r": pr_br["r"],
            "pearson_p": pr_br["p_value"],
        },
        "h2_performance": {
            "status": h2_status,
            "passed": h2_ok,
            "delta_sharpe": round(d_sh, 4) if d_sh is not None else None,
            "delta_max_dd": round(d_mdd, 4) if d_mdd is not None else None,
            "ttest_p": p_sh,
            "pearson_r": pr_sh["r"],
            "pearson_p": pr_sh["p_value"],
        },
    }


def compare_groups(
    universe_df: pd.DataFrame,
    prices_df: pd.DataFrame,
    sector: str = "All",
    start: str = "2018-01-01",
    end: str | None = None,
    window: int = 252,
    entry_z: float = 2.0,
    exit_z: float = 0.5,
    esg_threshold: float | None = None,
    pair_filter: str = "all",
    step: int = 21,
    z_window: int = 60,
    min_corr: float = 0.50,
    cost_bps: float = 5.0,
) -> dict[str, Any]:
    """Compare ESG-Close, ESG-Distant, and Price-Only pairs across intra-sector combinations."""
    end = end or dt.date.today().strftime("%Y-%m-%d")
    sub_u = universe_df if sector == "All" else universe_df[universe_df["sector"] == sector]
    sub_p = prices_df.loc[(prices_df.index >= pd.to_datetime(start)) & (prices_df.index <= pd.to_datetime(end))]

    pair_rows: list[dict[str, Any]] = []
    for sec, grp in sub_u.groupby("sector"):
        records = grp[grp["ticker"].isin(sub_p.columns)].to_dict("records")
        for row_a, row_b in combinations(records, 2):
            ta, tb = row_a["ticker"], row_b["ticker"]
            try:
                res = analyze_pair(
                    sub_p[ta],
                    sub_p[tb],
                    window=window,
                    step=step,
                    z_window=z_window,
                    entry_z=entry_z,
                    exit_z=exit_z,
                    min_corr=min_corr,
                    cost_bps=cost_bps,
                )
            except ValueError:
                continue
            pair_rows.append(
                {
                    "pair": f"{ta}/{tb}",
                    "ticker_a": ta,
                    "ticker_b": tb,
                    "company_a": row_a["company"],
                    "company_b": row_b["company"],
                    "sector": sec,
                    "esg_a": round(float(row_a["esg_risk"]), 2),
                    "esg_b": round(float(row_b["esg_risk"]), 2),
                    "esg_gap": round(abs(float(row_a["esg_risk"]) - float(row_b["esg_risk"])), 2),
                    **res["summary"],
                }
            )

    if not pair_rows:
        raise ValueError("No valid intra-sector pairs found for the selected filters.")

    total_universe_pairs = len(pair_rows)
    threshold = float(np.median([r["esg_gap"] for r in pair_rows])) if esg_threshold is None else float(esg_threshold)
    for r in pair_rows:
        r["esg_group"] = "ESG-Close" if r["esg_gap"] <= threshold else "ESG-Distant"

    if pair_filter == "winners":
        pair_rows = [r for r in pair_rows if r["total_return"] > 0]
    elif pair_filter == "profitable":
        pair_rows = [r for r in pair_rows if r["verdict"] == "Rentable"]

    esg_close = [r for r in pair_rows if r["esg_group"] == "ESG-Close"]
    esg_distant = [r for r in pair_rows if r["esg_group"] == "ESG-Distant"]
    price_only = [r for r in pair_rows if r["formation_eg_pvalue"] < 0.05]

    if pair_filter != "all":
        pair_rows.sort(key=lambda r: (-r["total_return"], -r["sharpe"]))
    else:
        pair_rows.sort(key=lambda r: (r["breakdown_rate"], -r["sharpe"]))

    groups = {
        "esg_close": _aggregate_group(esg_close),
        "esg_distant": _aggregate_group(esg_distant),
        "price_only": _aggregate_group(price_only),
        "all_pairs": _aggregate_group(pair_rows),
    }
    stats_tests = {
        "breakdown_rate_ttest": _welch_ttest(
            [r["breakdown_rate"] for r in esg_close],
            [r["breakdown_rate"] for r in esg_distant],
        ),
        "sharpe_ttest": _welch_ttest(
            [r["sharpe"] for r in esg_close],
            [r["sharpe"] for r in esg_distant],
        ),
    }

    return {
        "params": {
            "sector": sector,
            "start": start,
            "end": end,
            "window": window,
            "entry_z": entry_z,
            "exit_z": exit_z,
            "esg_threshold": round(threshold, 2),
            "pair_filter": pair_filter,
            "total_universe_pairs": total_universe_pairs,
            "min_corr": min_corr,
            "cost_bps": cost_bps,
        },
        "groups": groups,
        "stats_tests": stats_tests,
        "hypothesis_verdict": _evaluate_problematic(pair_rows, groups, stats_tests),
        "pairs": pair_rows,
    }
