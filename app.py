"""Minimal Flask REST API and single-page dashboard for ESG-Filtered Pairs Trading."""

from __future__ import annotations

import datetime as dt
import io
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from engine import analyze_pair, compare_groups, load_prices, load_universe, parse_esg_csv

APP_DIR = Path(__file__).resolve().parent
UNIVERSE_PATH = APP_DIR / "data" / "esg_universe.csv"
CACHE_PATH = APP_DIR / "data" / "prices_cache.csv"

app = Flask(__name__, template_folder=str(APP_DIR / "templates"))
STATE = {"universe": load_universe(UNIVERSE_PATH)}


def _today() -> str:
    return dt.date.today().strftime("%Y-%m-%d")


def _get_prices(start: str, end: str, tickers: list[str] | None = None):
    u = STATE["universe"]
    req_tickers = tickers or u["ticker"].tolist()
    return load_prices(req_tickers, start="2017-01-01", end=max(end, _today()), cache_path=CACHE_PATH)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/health")
def health():
    u = STATE["universe"]
    return jsonify(
        {
            "status": "ok",
            "tickers": int(len(u)),
            "sectors": sorted(u["sector"].unique().tolist()),
        }
    )


@app.route("/api/universe")
def universe():
    u = STATE["universe"]
    return jsonify(
        {
            "rows": u.to_dict("records"),
            "sectors": sorted(u["sector"].unique().tolist()),
            "default_start": "2018-01-01",
            "default_end": _today(),
        }
    )


@app.route("/api/upload-esg", methods=["POST"])
def upload_esg():
    file = request.files.get("file")
    if file is None or not file.filename:
        return jsonify({"error": "No CSV file uploaded under field 'file'."}), 400
    try:
        raw_text = file.read().decode("utf-8-sig")
        df = parse_esg_csv(io.StringIO(raw_text))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
    STATE["universe"] = df
    return jsonify(
        {
            "status": "updated",
            "tickers": int(len(df)),
            "sectors": sorted(df["sector"].unique().tolist()),
        }
    )


@app.route("/api/reset-esg", methods=["POST"])
def reset_esg():
    STATE["universe"] = load_universe(UNIVERSE_PATH)
    u = STATE["universe"]
    return jsonify(
        {
            "status": "reset",
            "tickers": int(len(u)),
            "sectors": sorted(u["sector"].unique().tolist()),
        }
    )


@app.route("/api/compare")
def api_compare():
    try:
        sector = request.args.get("sector", "All")
        start = request.args.get("start", "2018-01-01")
        end = request.args.get("end") or _today()
        window = max(60, min(756, int(request.args.get("window", 252))))
        entry_z = max(0.5, min(5.0, float(request.args.get("entry_z", 2.0))))
        exit_z = max(0.0, min(entry_z - 0.1, float(request.args.get("exit_z", 0.5))))
        raw_thresh = request.args.get("esg_threshold", "").strip()
        esg_threshold = float(raw_thresh) if raw_thresh != "" else None
        pair_filter = request.args.get("pair_filter", "all").strip().lower()
        if pair_filter not in {"all", "winners", "profitable"}:
            pair_filter = "all"

        u = STATE["universe"]
        prices = _get_prices(start, end)
        result = compare_groups(
            u,
            prices,
            sector=sector,
            start=start,
            end=end,
            window=window,
            entry_z=entry_z,
            exit_z=exit_z,
            esg_threshold=esg_threshold,
            pair_filter=pair_filter,
        )
        return jsonify(result)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Comparison failed: {exc}"}), 500


@app.route("/api/pair")
def api_pair():
    ticker_a = request.args.get("ticker_a", "").strip().upper()
    ticker_b = request.args.get("ticker_b", "").strip().upper()
    if not ticker_a or not ticker_b or ticker_a == ticker_b:
        return jsonify({"error": "Provide two distinct tickers: ticker_a and ticker_b."}), 400

    try:
        start = request.args.get("start", "2018-01-01")
        end = request.args.get("end") or _today()
        window = max(60, min(756, int(request.args.get("window", 252))))
        entry_z = max(0.5, min(5.0, float(request.args.get("entry_z", 2.0))))
        exit_z = max(0.0, min(entry_z - 0.1, float(request.args.get("exit_z", 0.5))))

        prices = _get_prices(start, end, [ticker_a, ticker_b])
        sub = prices.loc[(prices.index >= start) & (prices.index <= end)]
        if ticker_a not in sub.columns or ticker_b not in sub.columns:
            return jsonify({"error": f"Price history unavailable for {ticker_a}/{ticker_b}."}), 404

        res = analyze_pair(sub[ticker_a], sub[ticker_b], window=window, entry_z=entry_z, exit_z=exit_z)
        u = STATE["universe"].set_index("ticker")
        esg_a = float(u.loc[ticker_a, "esg_risk"]) if ticker_a in u.index else None
        esg_b = float(u.loc[ticker_b, "esg_risk"]) if ticker_b in u.index else None
        esg_gap = round(abs(esg_a - esg_b), 2) if (esg_a is not None and esg_b is not None) else None

        return jsonify(
            {
                "pair": f"{ticker_a}/{ticker_b}",
                "ticker_a": ticker_a,
                "ticker_b": ticker_b,
                "esg_a": esg_a,
                "esg_b": esg_b,
                "esg_gap": esg_gap,
                **res,
            }
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Pair analysis failed: {exc}"}), 500


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
