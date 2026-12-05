"""Minimal verification suite for the quantitative engine and Flask API."""

from __future__ import annotations

import io
import numpy as np
import pandas as pd

from app import app
from engine import analyze_pair, compare_groups, load_prices, load_universe, parse_esg_csv


def test_csv_validation():
    u = load_universe("data/esg_universe.csv")
    assert len(u) == 28
    assert set(["Utilities", "Consumer Staples", "Energy", "Information Technology"]).issubset(set(u["sector"]))

    valid = parse_esg_csv(io.StringIO("ticker,company,sector,esg_risk\nnee,NextEra,Utilities,25.0\nduk,Duke,Utilities,27.2\n"))
    assert list(valid["ticker"]) == ["NEE", "DUK"]

    try:
        parse_esg_csv(io.StringIO("ticker,company\nNEE,NextEra\n"))
        raise AssertionError("Expected ValueError for missing columns")
    except ValueError:
        pass


def test_cointegration_and_causality():
    rng = np.random.default_rng(42)
    dates = pd.bdate_range("2020-01-01", periods=700)

    # Cointegrated pair: log(A) = 1.1 * log(B) + stationary AR(1)
    rw = np.cumsum(rng.normal(0.0003, 0.012, size=700))
    eps = np.zeros(700)
    for t in range(1, 700):
        eps[t] = 0.65 * eps[t - 1] + rng.normal(0.0, 0.008)
    pb = pd.Series(100.0 * np.exp(rw), index=dates)
    pa = pd.Series(100.0 * np.exp(1.1 * rw + eps), index=dates)

    res_coint = analyze_pair(pa, pb, window=252, step=21)
    assert res_coint["summary"]["eg_pvalue"] < 0.05
    assert res_coint["summary"]["breakdown_rate"] < 0.30

    # Independent random walks should break down frequently
    rw2 = np.cumsum(rng.normal(0.0005, 0.018, size=700))
    pc = pd.Series(100.0 * np.exp(rw2), index=dates)
    res_broken = analyze_pair(pa, pc, window=252, step=21)
    assert res_broken["summary"]["breakdown_rate"] > 0.70
    assert res_broken["summary"]["breakdown_rate"] > res_coint["summary"]["breakdown_rate"]

    # Causality check: perturbing future prices after day 500 must not alter signals/equity before day 500
    pa_mod = pa.copy()
    pa_mod.iloc[500:] *= 1.8
    res_mod = analyze_pair(pa_mod, pb, window=252, step=21)
    cutoff_date = dates[499].strftime("%Y-%m-%d")
    pre_idx = [i for i, d in enumerate(res_coint["series"]["dates"]) if d <= cutoff_date]
    assert len(pre_idx) > 50
    for i in pre_idx:
        assert res_coint["series"]["zscore"][i] == res_mod["series"]["zscore"][i]
        assert res_coint["series"]["equity"][i] == res_mod["series"]["equity"][i]


def test_real_data_and_api():
    u = load_universe("data/esg_universe.csv")
    prices = load_prices(u["ticker"].tolist(), cache_path="data/prices_cache.csv", allow_download=False)
    assert prices.shape[1] >= 24, f"Expected >= 24 tickers in cache, got {prices.shape[1]}"

    cmp_res = compare_groups(u, prices, sector="Utilities")
    assert cmp_res["groups"]["esg_close"]["count"] > 0
    assert cmp_res["groups"]["esg_distant"]["count"] > 0

    client = app.test_client()
    assert client.get("/").status_code == 200
    assert client.get("/api/health").get_json()["status"] == "ok"
    assert len(client.get("/api/universe").get_json()["rows"]) == 28

    r_cmp = client.get("/api/compare?sector=Utilities&window=252")
    assert r_cmp.status_code == 200
    cmp_json = r_cmp.get_json()
    assert len(cmp_json["pairs"]) == 21  # C(7, 2) = 21
    assert "breakdown_rate_ttest" in cmp_json["stats_tests"]
    assert "sharpe_ttest" in cmp_json["stats_tests"]
    assert "h1_stability" in cmp_json["hypothesis_verdict"]

    r_pair = client.get("/api/pair?ticker_a=NEE&ticker_b=DUK")
    assert r_pair.status_code == 200
    pair_json = r_pair.get_json()
    assert np.isfinite(pair_json["summary"]["sharpe"])
    assert np.isfinite(pair_json["summary"]["corr"])
    assert pair_json["summary"]["verdict"] in {"Profitable", "Marginal", "Unprofitable"}
    assert "johansen_coint" not in pair_json["summary"]
    assert len(pair_json["rolling"]["correlations"]) > 5

    r_win = client.get("/api/compare?sector=All&pair_filter=winners")
    assert r_win.status_code == 200
    win_json = r_win.get_json()
    assert len(win_json["pairs"]) > 0
    assert all(p["total_return"] > 0 for p in win_json["pairs"])
    assert win_json["groups"]["esg_close"]["count"] + win_json["groups"]["esg_distant"]["count"] == len(win_json["pairs"])

    r_prof = client.get("/api/compare?sector=All&pair_filter=profitable")
    assert r_prof.status_code == 200
    prof_json = r_prof.get_json()
    assert all(p["verdict"] == "Profitable" and p["sharpe"] >= 0.30 for p in prof_json["pairs"])

    # Upload valid & invalid CSV
    bad = client.post("/api/upload-esg", data={"file": (io.BytesIO(b"bad,col\n1,2\n"), "bad.csv")})
    assert bad.status_code == 400
    good_csv = b"ticker,company,sector,esg_risk\nNEE,NextEra,Utilities,25.0\nDUK,Duke,Utilities,27.2\nSO,Southern,Utilities,38.6\n"
    good = client.post("/api/upload-esg", data={"file": (io.BytesIO(good_csv), "custom.csv")})
    assert good.status_code == 200
    assert good.get_json()["tickers"] == 3
    assert client.post("/api/reset-esg").status_code == 200


if __name__ == "__main__":
    test_csv_validation()
    test_cointegration_and_causality()
    test_real_data_and_api()
    print("ALL TESTS PASSED")
