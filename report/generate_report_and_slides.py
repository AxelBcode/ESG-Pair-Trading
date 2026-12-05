"""Generate empirical figures, Final Written Report PDF, and Final Individual Slides PPTX."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from engine import analyze_pair, compare_groups, load_prices, load_universe

REPORT_DIR = ROOT / "report"
FIG_DIR = REPORT_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

NAVY_HEX = "#1E2761"
NAVY2_HEX = "#2B3A82"
GOLD_HEX = "#C9A227"
ICE_HEX = "#CADCFC"
BG_HEX = "#F4F6FB"
SLATE_HEX = "#5A6472"
GREEN_HEX = "#1B7F5C"
RED_HEX = "#B8333A"

NAVY_RL = colors.HexColor(NAVY_HEX)
GOLD_RL = colors.HexColor(GOLD_HEX)
BG_RL = colors.HexColor(BG_HEX)
SLATE_RL = colors.HexColor(SLATE_HEX)

NAVY_RGB = RGBColor(0x1E, 0x27, 0x61)
NAVY2_RGB = RGBColor(0x2B, 0x3A, 0x82)
GOLD_RGB = RGBColor(0xC9, 0xA2, 0x27)
ICE_RGB = RGBColor(0xCA, 0xDC, 0xFC)
BG_RGB = RGBColor(0xF4, 0xF6, 0xFB)
TEXT_RGB = RGBColor(0x1B, 0x1B, 0x1F)
SLATE_RGB = RGBColor(0x5A, 0x64, 0x72)
WHITE_RGB = RGBColor(0xFF, 0xFF, 0xFF)
GREEN_RGB = RGBColor(0x1B, 0x7F, 0x5C)
RED_RGB = RGBColor(0xB8, 0x33, 0x3A)


def compute_all_empirical_data():
    u = load_universe(ROOT / "data" / "esg_universe.csv")
    p = load_prices(u["ticker"].tolist(), cache_path=ROOT / "data" / "prices_cache.csv", allow_download=False)
    all_cmp = compare_groups(u, p, sector="All")
    by_sector = {sec: compare_groups(u, p, sector=sec) for sec in sorted(u["sector"].unique())}
    sub_p = p.loc["2018-01-01":]
    pair_close = analyze_pair(sub_p["DUK"], sub_p["AEP"], window=252, step=42, entry_z=2.0, exit_z=0.5, cost_bps=5.0)
    pair_dist = analyze_pair(sub_p["NEE"], sub_p["SO"], window=252, step=42, entry_z=2.0, exit_z=0.5, cost_bps=5.0)
    return u, all_cmp, by_sector, pair_close, pair_dist


def generate_figures(u: pd.DataFrame, all_cmp: dict, by_sector: dict, pair_close: dict, pair_dist: dict) -> dict[str, Path]:
    plt.rcParams.update({"font.sans-serif": "DejaVu Sans", "axes.edgecolor": "#CCCCCC", "axes.linewidth": 0.8})
    paths: dict[str, Path] = {}

    # Figure 1: ESG Risk Universe across 4 sectors
    fig, ax = plt.subplots(figsize=(10.5, 4.4), dpi=200)
    sec_colors = {
        "Utilities": NAVY_HEX,
        "Consumer Staples": GREEN_HEX,
        "Energy": RED_HEX,
        "Information Technology": GOLD_HEX,
    }
    u_sorted = u.sort_values(["sector", "esg_risk"]).reset_index(drop=True)
    bar_colors = [sec_colors[s] for s in u_sorted["sector"]]
    bars = ax.bar(u_sorted["ticker"], u_sorted["esg_risk"], color=bar_colors, width=0.68)
    ax.set_ylabel("Sustainalytics ESG Risk Score (lower = lower risk)", fontsize=9.5)
    ax.set_title("Study Universe: 28 S&P 500 Equities Across 4 Sectors & Intra-Sector ESG Dispersion", fontsize=11, fontweight="bold", color=NAVY_HEX, pad=10)
    ax.tick_params(axis="x", labelsize=8, rotation=45)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    for bar, val in zip(bars, u_sorted["esg_risk"]):
        ax.text(bar.get_x() + bar.get_width() / 2, val + 0.6, f"{val:.1f}", ha="center", va="bottom", fontsize=7)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c, label=s) for s, c in sec_colors.items()]
    ax.legend(handles=handles, frameon=False, ncol=4, loc="upper left", fontsize=8.5)
    ax.set_ylim(0, max(u_sorted["esg_risk"]) + 7)
    plt.tight_layout()
    p1 = FIG_DIR / "fig1_esg_universe.png"
    fig.savefig(p1, dpi=200)
    plt.close(fig)
    paths["fig1"] = p1

    # Figure 2: Group Comparison (ESG-Close vs ESG-Distant vs Price-Only)
    g = all_cmp["groups"]
    labels = [
        f"ESG-Close\n(n={g['esg_close']['count']}, gap≤{all_cmp['params']['esg_threshold']})",
        f"ESG-Distant\n(n={g['esg_distant']['count']}, gap>{all_cmp['params']['esg_threshold']})",
        f"Price-Only\n(n={g['price_only']['count']}, form. p<0.05)",
    ]
    keys = ["esg_close", "esg_distant", "price_only"]
    palette = [GREEN_HEX, RED_HEX, NAVY_HEX]

    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.8), dpi=200)
    specs = [
        ("mean_breakdown_rate", "Mean Breakdown Rate (%)", 100.0, ".1f"),
        ("mean_sharpe", "Mean Sharpe Ratio", 1.0, ".3f"),
        ("mean_max_drawdown", "Mean Max Drawdown (%)", 100.0, ".1f"),
    ]
    for ax, (metric, title, scale, fmt) in zip(axes, specs):
        vals = [g[k][metric] * scale for k in keys]
        b = ax.bar(range(3), vals, color=palette, width=0.55)
        ax.set_xticks(range(3))
        ax.set_xticklabels(["ESG-Close", "ESG-Distant", "Price-Only"], fontsize=8.5)
        ax.set_title(title, fontsize=9.5, fontweight="bold", color=NAVY_HEX)
        ax.axhline(0, color="#666666", linewidth=0.7)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        for rect, v in zip(b, vals):
            va = "bottom" if v >= 0 else "top"
            offset = 0.015 * (max(abs(x) for x in vals) + 0.01) * (1 if v >= 0 else -1)
            ax.text(rect.get_x() + rect.get_width() / 2, v + offset, format(v, fmt), ha="center", va=va, fontsize=8.5, fontweight="bold")
        ymin, ymax = ax.get_ylim()
        ax.set_ylim(ymin * 1.18 if ymin < 0 else 0, ymax * 1.15 if ymax > 0 else 0.02)

    t_br = all_cmp["stats_tests"]["breakdown_rate_ttest"]["p_value"]
    t_sh = all_cmp["stats_tests"]["sharpe_ttest"]["p_value"]
    fig.suptitle(
        f"All-Sector Group Comparison (2018–2026, n=84 pairs) | Welch t-test p: Breakdown={t_br:.4f}, Sharpe={t_sh:.4f}",
        fontsize=10.5,
        fontweight="bold",
        color=NAVY_HEX,
        y=0.99,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    p2 = FIG_DIR / "fig2_group_comparison.png"
    fig.savefig(p2, dpi=200)
    plt.close(fig)
    paths["fig2"] = p2

    # Figure 3: Sector-by-sector Breakdown Rate & Sharpe
    sectors = list(by_sector.keys())
    short_sec = ["Staples", "Energy", "Info Tech", "Utilities"]
    close_br = [by_sector[s]["groups"]["esg_close"]["mean_breakdown_rate"] * 100 for s in sectors]
    dist_br = [by_sector[s]["groups"]["esg_distant"]["mean_breakdown_rate"] * 100 for s in sectors]
    close_sh = [by_sector[s]["groups"]["esg_close"]["mean_sharpe"] for s in sectors]
    dist_sh = [by_sector[s]["groups"]["esg_distant"]["mean_sharpe"] for s in sectors]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 3.8), dpi=200)
    x = np.arange(len(sectors))
    w = 0.36
    ax1.bar(x - w / 2, close_br, w, label="ESG-Close", color=GREEN_HEX)
    ax1.bar(x + w / 2, dist_br, w, label="ESG-Distant", color=RED_HEX)
    ax1.set_xticks(x)
    ax1.set_xticklabels(short_sec, fontsize=9)
    ax1.set_ylabel("Breakdown Rate (%)")
    ax1.set_ylim(85, 100)
    ax1.set_title("Rolling Breakdown Rate by Sector", fontsize=10, fontweight="bold", color=NAVY_HEX)
    ax1.legend(frameon=False, fontsize=8.5)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    e_p = by_sector["Energy"]["stats_tests"]["breakdown_rate_ttest"]["p_value"]
    ax1.text(1, 97.6, f"p = {e_p:.3f}", ha="center", fontsize=8.5, fontweight="bold", color=NAVY_HEX)

    ax2.bar(x - w / 2, close_sh, w, label="ESG-Close", color=GREEN_HEX)
    ax2.bar(x + w / 2, dist_sh, w, label="ESG-Distant", color=RED_HEX)
    ax2.axhline(0, color="#666666", linewidth=0.8)
    ax2.set_xticks(x)
    ax2.set_xticklabels(short_sec, fontsize=9)
    ax2.set_ylabel("Mean Sharpe Ratio")
    ax2.set_title("Mean Out-of-Sample Sharpe by Sector", fontsize=10, fontweight="bold", color=NAVY_HEX)
    ax2.legend(frameon=False, fontsize=8.5)
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    plt.tight_layout()
    p3 = FIG_DIR / "fig3_sector_breakdown.png"
    fig.savefig(p3, dpi=200)
    plt.close(fig)
    paths["fig3"] = p3

    # Figure 4: Utilities Case Study — DUK/AEP (ESG-Close, gap=4.2) vs NEE/SO (ESG-Distant, gap=13.6)
    fig, axes = plt.subplots(3, 1, figsize=(10.2, 6.4), dpi=200)
    d_c = pd.to_datetime(pair_close["series"]["dates"])
    d_d = pd.to_datetime(pair_dist["series"]["dates"])
    rd_c = pd.to_datetime(pair_close["rolling"]["dates"])
    rd_d = pd.to_datetime(pair_dist["rolling"]["dates"])

    axes[0].plot(d_c, pair_close["series"]["zscore"], color=GREEN_HEX, lw=1.0, label="DUK/AEP (ESG-Close, gap=4.2)")
    axes[0].plot(d_d, pair_dist["series"]["zscore"], color=RED_HEX, lw=0.9, alpha=0.75, label="NEE/SO (ESG-Distant, gap=13.6)")
    axes[0].axhline(2.0, color=GOLD_HEX, ls="--", lw=1.0)
    axes[0].axhline(-2.0, color=GOLD_HEX, ls="--", lw=1.0)
    axes[0].set_title("Utilities Case Study: Causal Spread Z-Score, Rolling Cointegration & Equity Curve", fontsize=10.5, fontweight="bold", color=NAVY_HEX)
    axes[0].set_ylabel("Z-score")
    axes[0].legend(frameon=False, loc="upper right", fontsize=8.5)
    axes[0].grid(alpha=0.25)

    axes[1].plot(rd_c, pair_close["rolling"]["pvalues"], color=GREEN_HEX, lw=1.5, marker="o", ms=2.5, label=f"DUK/AEP (Breakdown={pair_close['summary']['breakdown_rate']*100:.1f}%)")
    axes[1].plot(rd_d, pair_dist["rolling"]["pvalues"], color=RED_HEX, lw=1.3, alpha=0.85, label=f"NEE/SO (Breakdown={pair_dist['summary']['breakdown_rate']*100:.1f}%)")
    axes[1].axhline(0.05, color="#333333", ls="--", lw=1.1, label="p = 0.05 threshold")
    axes[1].set_ylabel("252d EG p-val")
    axes[1].set_ylim(-0.04, 1.24)
    axes[1].legend(frameon=False, loc="upper center", ncol=3, fontsize=8.0)
    axes[1].grid(alpha=0.25)

    axes[2].plot(d_c, pair_close["series"]["equity"], color=GREEN_HEX, lw=1.6, label=f"DUK/AEP Equity (Sharpe={pair_close['summary']['sharpe']:.2f}, MaxDD={pair_close['summary']['max_drawdown']*100:.1f}%)")
    axes[2].plot(d_d, pair_dist["series"]["equity"], color=RED_HEX, lw=1.4, label=f"NEE/SO Equity (Sharpe={pair_dist['summary']['sharpe']:.2f}, MaxDD={pair_dist['summary']['max_drawdown']*100:.1f}%)")
    axes[2].axhline(1.0, color="#888888", ls=":", lw=0.9)
    axes[2].set_ylabel("Equity (1.0=Start)")
    axes[2].legend(frameon=False, loc="upper left", fontsize=8.5)
    axes[2].grid(alpha=0.25)

    plt.tight_layout()
    p4 = FIG_DIR / "fig4_case_study_pairs.png"
    fig.savefig(p4, dpi=200)
    plt.close(fig)
    paths["fig4"] = p4
    return paths


def _table_style(header_bg=NAVY_RL):
    return TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG_RL]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ])


def build_written_report(u: pd.DataFrame, all_cmp: dict, by_sector: dict, pair_close: dict, pair_dist: dict, figs: dict[str, Path]) -> Path:
    pdf_path = REPORT_DIR / "411480091_Axel-BAUER_ESG-Pair-Trading_Final-Written-Report.pdf"
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=2.1 * cm,
        rightMargin=2.1 * cm,
        topMargin=2.1 * cm,
        bottomMargin=2.0 * cm,
        title="ESG-Filtered Pairs Trading: A Cointegration Stability Study",
        author="Axel Bauer",
    )

    base = getSampleStyleSheet()
    s_title = ParagraphStyle("TitleCustom", parent=base["Title"], fontName="Helvetica-Bold", fontSize=20, leading=25, textColor=NAVY_RL, alignment=TA_CENTER, spaceAfter=12)
    s_sub = ParagraphStyle("SubCustom", parent=base["Normal"], fontName="Helvetica", fontSize=11.5, leading=16, textColor=SLATE_RL, alignment=TA_CENTER, spaceAfter=8)
    s_h1 = ParagraphStyle("H1Custom", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=NAVY_RL, spaceBefore=14, spaceAfter=6)
    s_h2 = ParagraphStyle("H2Custom", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=11.2, leading=15, textColor=colors.HexColor(NAVY2_HEX), spaceBefore=10, spaceAfter=4)
    s_body = ParagraphStyle("BodyCustom", parent=base["Normal"], fontName="Helvetica", fontSize=9.8, leading=14.2, alignment=TA_JUSTIFY, spaceAfter=7)
    s_eq = ParagraphStyle("EqCustom", parent=base["Normal"], fontName="Courier-Bold", fontSize=9.2, leading=13, alignment=TA_CENTER, backColor=BG_RL, borderPadding=6, spaceBefore=4, spaceAfter=8)
    s_cap = ParagraphStyle("CapCustom", parent=base["Normal"], fontName="Helvetica-Oblique", fontSize=8.3, leading=11, textColor=SLATE_RL, alignment=TA_CENTER, spaceAfter=10)
    s_ref = ParagraphStyle("RefCustom", parent=base["Normal"], fontName="Helvetica", fontSize=8.6, leading=12.2, leftIndent=14, firstLineIndent=-14, spaceAfter=4)
    s_cell = ParagraphStyle("CellCustom", parent=base["Normal"], fontName="Helvetica", fontSize=8.3, leading=11.2, textColor=colors.HexColor("#1B1B1F"))
    s_cell_bold = ParagraphStyle("CellBold", parent=s_cell, fontName="Helvetica-Bold", textColor=NAVY_RL)
    s_cell_hdr = ParagraphStyle("CellHdr", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.5, leading=11.2, textColor=colors.white)

    def make_table(rows: list[list[str]], col_widths: list[float], first_col_bold: bool = False):
        wrapped = []
        for r_i, row in enumerate(rows):
            out_row = []
            for c_i, val in enumerate(row):
                st = s_cell_hdr if r_i == 0 else (s_cell_bold if (first_col_bold and c_i == 0) else s_cell)
                out_row.append(Paragraph(val, st))
            wrapped.append(out_row)
        t = Table(wrapped, colWidths=col_widths, repeatRows=1)
        t.setStyle(_table_style())
        return t

    g = all_cmp["groups"]
    st = all_cmp["stats_tests"]
    hv = all_cmp["hypothesis_verdict"]
    e_t = by_sector["Energy"]["stats_tests"]["breakdown_rate_ttest"]["p_value"]
    u_g = by_sector["Utilities"]["groups"]
    s_g = by_sector["Consumer Staples"]["groups"]
    it_g = by_sector["Information Technology"]["groups"]
    e_g = by_sector["Energy"]["groups"]

    def add_header_footer(canvas, doc_obj):
        canvas.saveState()
        page_num = canvas.getPageNumber()
        if page_num > 1:
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(SLATE_RL)
            canvas.drawString(2.1 * cm, A4[1] - 1.3 * cm, "Sustainability & ESG Data Analytics (Fall 2026) — Final Individual Report")
            canvas.drawRightString(A4[0] - 2.1 * cm, A4[1] - 1.3 * cm, "Axel Bauer (411480091)")
            canvas.setStrokeColor(GOLD_RL)
            canvas.setLineWidth(0.7)
            canvas.line(2.1 * cm, A4[1] - 1.45 * cm, A4[0] - 2.1 * cm, A4[1] - 1.45 * cm)
            canvas.drawCentredString(A4[0] / 2.0, 1.15 * cm, f"Page {page_num}")
        canvas.restoreState()

    story = []
    # Cover Page
    story.append(Spacer(1, 1.5 * cm))
    story.append(Paragraph("Sustainability and ESG Data Analytics (Fall 2026)<br/>Final Individual Written Report", s_sub))
    story.append(Spacer(1, 0.8 * cm))
    story.append(Paragraph("ESG-Filtered Pairs Trading:<br/>A Cointegration Stability Study", s_title))
    story.append(Paragraph(
        "Empirical Investigation of Intra-Sector ESG Risk Similarity as a Selection Filter Against Cointegration Breakdown",
        s_sub,
    ))
    story.append(Spacer(1, 1.0 * cm))

    meta_rows = [
        [Paragraph("Student Name &amp; ID", s_cell_bold), Paragraph("Axel BAUER (411480091)", s_cell)],
        [Paragraph("Affiliation", s_cell_bold), Paragraph("Exchange Student, Engineering Program — ESILV Paris / NTPU", s_cell)],
        [Paragraph("Instructor", s_cell_bold), Paragraph("Min-Yuh Day, Ph.D.", s_cell)],
        [Paragraph("Date", s_cell_bold), Paragraph("December 3, 2026", s_cell)],
        [Paragraph("Keywords", s_cell_bold), Paragraph("Pairs Trading, Statistical Arbitrage, Cointegration, ESG Screening, Quantitative Trading", s_cell)],
        [Paragraph("Code &amp; Flask API", s_cell_bold), Paragraph("https://github.com/AxelBcode/ESG-Pair-Trading", s_cell)],
    ]
    meta_tbl = Table(meta_rows, colWidths=[4.5 * cm, 11.7 * cm])
    meta_tbl.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, -1), BG_RL),
        ("BOX", (0, 0), (-1, -1), 0.8, NAVY_RL),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
    ]))
    story.append(meta_tbl)
    story.append(Spacer(1, 1.0 * cm))

    story.append(Paragraph("Abstract (5W1H, N+3i Structure)", s_h1))
    story.append(Paragraph(
        "<b>Background:</b> Pairs trading is a classic market-neutral statistical arbitrage strategy that relies on long-run "
        "cointegration between economically linked equities, typically selected within the same industry sector. "
        "<b>Motivation:</b> Despite sector matching, cointegrated pairs frequently suffer sudden structural breakdowns caused by "
        "idiosyncratic regulatory, environmental, or governance shocks—a risk that price-only selection rules do not capture. "
        "<b>Objective:</b> This study tests whether same-sector stock pairs with similar Sustainalytics ESG Risk scores exhibit "
        "(a) lower rolling cointegration breakdown rates and (b) superior risk-adjusted trading performance compared with ESG-distant "
        "and price-only pairs. "
        "<b>Methods:</b> Using 28 liquid S&amp;P 500 equities across four sectors (Utilities, Consumer Staples, Energy, Information "
        "Technology) over 2018–2026 (84 intra-sector pairs), we implement an open-source Python statistical engine and Flask REST API "
        "combining daily return correlations, 252-day rolling Engle-Granger cointegration tests, Welch t-tests, Pearson correlations, and "
        "a zero-lookahead z-score strategy (5 bps transaction cost). "
        "<b>Expected Results &amp; Managerial Implications:</b> Empirical results show that ESG-Close pairs maintain higher return "
        f"correlation ({g['esg_close']['mean_corr']:.3f} vs. {g['esg_distant']['mean_corr']:.3f}), lower mean rolling breakdown rate "
        f"({g['esg_close']['mean_breakdown_rate']*100:.1f}% vs. {g['esg_distant']['mean_breakdown_rate']*100:.1f}%, Welch p = "
        f"{st['breakdown_rate_ttest']['p_value']:.4f}; Pearson r = {hv['h1_stability']['pearson_r']:+.3f}), improved mean Sharpe "
        f"({g['esg_close']['mean_sharpe']:.3f} vs. {g['esg_distant']['mean_sharpe']:.3f}), and shallower maximum drawdown "
        f"({g['esg_close']['mean_max_drawdown']*100:.1f}% vs. {g['esg_distant']['mean_max_drawdown']*100:.1f}%). "
        "For portfolio managers, ESG similarity offers a simple, transparent pre-screening rule alongside price cointegration.",
        s_body,
    ))
    story.append(PageBreak())

    # Chapter 1
    story.append(Paragraph("Chapter 1. Introduction", s_h1))
    story.append(Paragraph("1.1 Research Background", s_h2))
    story.append(Paragraph(
        "Statistical arbitrage through pairs trading emerged in the mid-1980s and remains a cornerstone of market-neutral hedge fund "
        "portfolios (Gatev, Goetzmann, &amp; Rouwenhorst, 2006). The premise is straightforward: two equities sharing common economic "
        "drivers—typically competitors within the same sector—exhibit an equilibrium price relationship such that their log-price spread "
        "remains stationary over time. When temporary supply-demand imbalances push the spread away from its equilibrium mean, traders "
        "go long the underperforming asset and short the outperforming asset, capturing profits upon mean reversion while maintaining "
        "near-zero net exposure to broad market beta.",
        s_body,
    ))
    story.append(Paragraph(
        "Parallel to developments in quantitative trading, Environmental, Social, and Governance (ESG) metrics have transitioned from "
        "discretionary ethical screens to systematic risk indicators. Rating agencies such as Sustainalytics quantify unmanaged corporate "
        "ESG risk across carbon transition exposure, labor and safety governance, and regulatory compliance. As institutional capital "
        "and regulatory enforcement increasingly price sustainability externalities into asset valuations (Pedersen, Fitzgibbons, &amp; "
        "Pomorski, 2021), ESG profiles capture real non-financial risk exposures shared by comparable firms.",
        s_body,
    ))

    story.append(Paragraph("1.2 Research Motivation", s_h2))
    story.append(Paragraph(
        "The primary operational failure mode of pairs trading is <i>cointegration breakdown</i> (Do &amp; Faff, 2010; Clegg &amp; Krauss, "
        "2018). When a structural shock alters the fundamental trajectory of one firm relative to its peer, the spread ceases to mean-revert "
        "and diverges permanently, converting a convergence trade into an unbounded directional loss. Classical pair-selection heuristics—"
        "same GICS sector, market capitalization matching, or historical distance and cointegration p-values—rely exclusively on backward-looking "
        "price co-movement or coarse industry labels. Yet two companies inside the same sector can hold sharply different ESG risk exposures: "
        "for example, within U.S. Utilities, NextEra Energy (Sustainalytics ESG Risk = 25.0) is heavily weighted toward regulated renewables, "
        "whereas Southern Company (ESG Risk = 38.6) faced multi-billion-dollar coal and nuclear cost overruns such as the 2017 Kemper plant "
        "abandonment. Similarly, in Energy, oilfield service providers (SLB, Baker Hughes) carry distinct transition profiles compared to "
        "high-carbon upstream producers (ExxonMobil, Occidental Petroleum). Existing literature has largely neglected whether ESG similarity "
        "mitigates structural cointegration breakdown.",
        s_body,
    ))

    story.append(Paragraph("1.3 Research Objective & Hypotheses", s_h2))
    story.append(Paragraph(
        "This study investigates the central research question: <i>Do same-sector stock pairs with similar ESG risk scores exhibit "
        "(a) more stable cointegration over time and (b) superior risk-adjusted trading performance than ESG-distant pairs or pairs "
        "selected on price criteria alone?</i> Formally, we evaluate two testable hypotheses:",
        s_body,
    ))
    story.append(Paragraph(
        "<b>H1 (Cointegration Stability):</b> Intra-sector pairs with a small ESG risk score gap (ESG-Close) exhibit a lower rolling "
        "cointegration breakdown rate than ESG-Distant intra-sector pairs.<br/>"
        "<b>H2 (Risk-Adjusted Performance):</b> ESG-Close pairs deliver higher out-of-sample Sharpe ratios and shallower maximum "
        "drawdowns under a causal z-score mean-reversion rule than ESG-Distant pairs.",
        s_body,
    ))

    story.append(Paragraph("1.4 Expected Research Contributions and Managerial Implications", s_h2))
    story.append(Paragraph(
        "Academically, this work bridges statistical arbitrage econometrics and sustainable finance by testing ESG similarity as a "
        "structural stability determinant rather than a directional alpha factor. Practically, the accompanying Python engine and Flask "
        "API provide portfolio managers and risk analysts with an interactive tool to screen candidate pairs before capital allocation, "
        "reducing exposure to idiosyncratic sustainability shocks.",
        s_body,
    ))

    # Chapter 2
    story.append(PageBreak())
    story.append(Paragraph("Chapter 2. Literature Review / Related Work", s_h1))
    story.append(Paragraph("2.1 Statistical Arbitrage and Cointegration Frameworks", s_h2))
    story.append(Paragraph(
        "Gatev et al. (2006) established the academic benchmark for pairs trading using a non-parametric normalized price-distance rule on "
        "U.S. equities (1962–2002), reporting positive excess returns but noting that profitability shrinks when pairs fail to converge. "
        "Vidyamurthy (2004) formalized pairs trading within the Engle and Granger (1987) error-correction and Johansen (1991) multivariate "
        "cointegration frameworks, demonstrating that stationary linear combinations of non-stationary I(1) log prices provide stronger "
        "theoretical mean-reversion guarantees than Euclidean price distance. Krauss (2017) surveyed subsequent extensions—including time-series "
        "Kalman filters, stochastic control, and machine learning—concluding that regime shifts and parameter instability remain the primary "
        "bottleneck to live profitability.",
        s_body,
    ))

    story.append(Paragraph("2.2 Cointegration Breakdown and Structural Divergence", s_h2))
    story.append(Paragraph(
        "Subsequent empirical replications documented a secular decline in naive pairs-trading returns driven by arbitrage crowding and "
        "non-convergence risk (Do &amp; Faff, 2010). Clegg and Krauss (2018) introduced partial cointegration models to allow transitory "
        "and permanent spread components, confirming that structural breaks dominate tail losses. Multi-objective portfolio optimization "
        "approaches such as Krink and Paterlini (2011) further underscore the importance of balancing return against drawdown and tail risk "
        "in real-world quantitative strategies.",
        s_body,
    ))

    story.append(Paragraph("2.3 ESG Risk, Common Shocks, and Asset Co-Movement", s_h2))
    story.append(Paragraph(
        "Meta-analyses across more than 2,000 empirical studies demonstrate a predominantly non-negative relationship between corporate "
        "ESG performance and financial resilience (Friede, Busch, &amp; Bassen, 2015). Equilibrium models show that ESG preferences and "
        "transition risk act as priced state variables (Pástor, Stambaugh, &amp; Taylor, 2021; Pedersen et al., 2021), while rating "
        "disagreement across providers introduces noise that affects cross-sectional dispersion (Berg, Kölbel, &amp; Rigobon, 2022; Avramov "
        "et al., 2022). However, almost all ESG-finance studies focus on long-only factor tilts or momentum, leaving market-neutral "
        "cointegration stability largely unexplored.",
        s_body,
    ))

    story.append(Paragraph("2.4 Comparative Synthesis and Research Gap", s_h2))
    lit_tbl = make_table([
        ["Stream", "Representative Studies", "Core Contribution", "Unaddressed Gap"],
        ["Distance &amp; Cointegration Pairs", "Gatev et al. (2006); Vidyamurthy (2004); Krauss (2017)", "Formalized I(1) spread stationarity &amp; z-score execution", "Price-only filters ignore non-financial shock asymmetry"],
        ["Breakdown &amp; Tail Risk", "Do &amp; Faff (2010); Clegg &amp; Krauss (2018); Krink &amp; Paterlini (2011)", "Identified non-convergence as primary source of drawdowns", "No fundamental ESG similarity pre-filter tested"],
        ["ESG Pricing &amp; Co-Movement", "Friede et al. (2015); Pástor et al. (2021); Berg et al. (2022)", "Linked ESG risk to cost of capital &amp; climate transition exposure", "Focuses on directional portfolios, not market-neutral pairs"],
        ["This Study", "Bauer (2026) — Prototype &amp; Flask API", "Tests Sustainalytics ESG gap vs. 252d rolling breakdown &amp; Sharpe", "Bridges ESG risk similarity and cointegration stability"],
    ], [3.2 * cm, 4.2 * cm, 4.5 * cm, 4.3 * cm], first_col_bold=True)
    story.append(lit_tbl)
    story.append(Paragraph("Table 1: Positioning of the current study relative to pairs trading and ESG finance literature.", s_cap))

    # Chapter 3
    story.append(PageBreak())
    story.append(Paragraph("Chapter 3. Research Method", s_h1))
    story.append(Paragraph("3.1 Research Design and System Architecture", s_h2))
    story.append(Paragraph(
        "The empirical pipeline is implemented in Python (<font name=\"Courier\">engine.py</font>) and exposed through a lightweight Flask REST API and single-page "
        "analytical dashboard (<font name=\"Courier\">app.py</font>, <font name=\"Courier\">templates/index.html</font>). The architecture follows four sequential stages: (1) load an equity "
        "universe CSV with Sustainalytics ESG Risk scores and daily adjusted close prices (cached locally from Yahoo Finance); (2) form "
        "all intra-sector pairs and partition them at the median absolute ESG risk gap into ESG-Close and ESG-Distant groups alongside a "
        "price-only cointegrated baseline; (3) compute return correlations and 252-day rolling Engle-Granger p-values; and "
        "(4) execute a strictly causal z-score mean-reversion backtest evaluated via Welch t-tests and Pearson correlation.",
        s_body,
    ))

    story.append(Paragraph("3.2 Data Collection and Universe Construction", s_h2))
    story.append(Paragraph(
        "Our empirical dataset comprises 28 liquid S&amp;P 500 equities across four economically distinct sectors (7 firms per sector, "
        "yielding C(7,2) = 21 pairs per sector and 84 intra-sector pairs in total) over January 2018 – December 2026 (with 2017 available "
        "for warm-up). Sustainalytics ESG Risk scores (0–100 scale, where lower scores denote lower unmanaged ESG risk) span low-risk "
        "to high-risk profiles within each sector to ensure meaningful cross-sectional dispersion.",
        s_body,
    ))
    story.append(RLImage(str(figs["fig1"]), width=16.0 * cm, height=6.7 * cm))
    story.append(Paragraph("Figure 1: Sustainalytics ESG Risk dispersion across the 28-equity, 4-sector S&amp;P 500 universe.", s_cap))

    # Universe summary table by sector
    sec_rows = [["Sector", "Equities (Sustainalytics ESG Risk)", "ESG Range", "Pairs (N)", "Median Gap"]]
    for sec in sorted(u["sector"].unique()):
        sub = u[u["sector"] == sec].sort_values("esg_risk")
        txt = ", ".join(f"{r.ticker} ({r.esg_risk:.1f})" for r in sub.itertuples())
        rng = f"{sub['esg_risk'].min():.1f} – {sub['esg_risk'].max():.1f}"
        sec_rows.append([sec, txt, rng, "21", f"{by_sector[sec]['params']['esg_threshold']:.2f}"])
    u_tbl = make_table(sec_rows, [3.1 * cm, 7.6 * cm, 2.0 * cm, 1.6 * cm, 1.9 * cm], first_col_bold=True)
    story.append(u_tbl)
    story.append(Paragraph("Table 2: Sector composition, Sustainalytics ESG Risk scores, and intra-sector median gap cutoffs.", s_cap))

    story.append(Paragraph("3.3 Econometric Specification: Correlation, Engle-Granger &amp; Rolling Stability", s_h2))
    story.append(Paragraph(
        "For any same-sector equity pair (A, B), we first compute the linear Pearson correlation of daily returns as a simple co-movement "
        "baseline, then model log prices ln(P_A,t) and ln(P_B,t) via the Engle-Granger two-step procedure (Engle &amp; Granger, 1987). "
        "We estimate the hedge ratio beta by Ordinary Least Squares (OLS) and run a 1-lag Augmented Dickey-Fuller test on residuals:",
        s_body,
    ))
    story.append(Paragraph("S_t = ln(P_A,t) - alpha - beta * ln(P_B,t)   |   H0: gamma = 0 (no cointegration) rejected if p &lt; 0.05", s_eq))
    story.append(Paragraph(
        "To quantify temporal stability simply, we slide a 252-trading-day (1-year) rolling window in 42-day (~bi-monthly) steps across "
        "2018–2026 and define the <b>cointegration breakdown rate</b> as the proportion of rolling windows in which the Engle-Granger null "
        "cannot be rejected (p &gt;= 0.05). A lower breakdown rate indicates a more durable equilibrium relationship.",
        s_body,
    ))

    story.append(Paragraph("3.4 Causal Z-Score Backtest and Simple Statistical Tests", s_h2))
    story.append(Paragraph(
        "To eliminate lookahead bias, hedge ratios (alpha_t, beta_t) are estimated strictly on trailing 252-day windows [t-252 : t). "
        "The spread S_t is standardized into a causal z-score using a trailing 60-day rolling mean and standard deviation shifted by one "
        "trading day (t-1). Positions follow standard rules: short-spread (-1) when z_t &gt; 2.0, long-spread (+1) when z_t &lt; -2.0, and "
        "flat (0) when |z_t| &lt; 0.5, deducting 5 bps per leg (10 bps per spread transition). Group differences (ESG-Close vs. ESG-Distant) "
        "are tested using two-sided <b>Welch's t-tests</b> alongside linear <b>Pearson correlation (r)</b> between ESG risk gap and each metric.",
        s_body,
    ))

    # Chapter 4
    story.append(PageBreak())
    story.append(Paragraph("Chapter 4. Expected Results &amp; Empirical Prototype Findings", s_h1))
    story.append(Paragraph("4.1 Empirical Prototype Results: ESG-Close vs. ESG-Distant vs. Price-Only", s_h2))
    story.append(Paragraph(
        f"Evaluating all {g['all_pairs']['count']} intra-sector pairs over 2018–2026 (median ESG gap cutoff = {all_cmp['params']['esg_threshold']:.2f} "
        "points) shows consistent directional alignment with both hypotheses, with the research question <b>partially confirmed</b> overall. "
        f"As shown in Table 3 and Figure 2, ESG-Close pairs (n = {g['esg_close']['count']}, mean gap = {g['esg_close']['mean_esg_gap']:.2f}) "
        f"exhibit stronger daily return correlation ({g['esg_close']['mean_corr']:.3f} vs. {g['esg_distant']['mean_corr']:.3f}) and a lower "
        f"rolling breakdown rate ({g['esg_close']['mean_breakdown_rate']*100:.2f}% vs. {g['esg_distant']['mean_breakdown_rate']*100:.2f}%, "
        f"Welch t = {st['breakdown_rate_ttest']['t_stat']:.2f}, p = {st['breakdown_rate_ttest']['p_value']:.4f}; Pearson r = {hv['h1_stability']['pearson_r']:+.3f}).",
        s_body,
    ))
    story.append(Paragraph(
        f"On trading performance, ESG-Close pairs outperform ESG-Distant pairs on mean Sharpe ({g['esg_close']['mean_sharpe']:.3f} vs. "
        f"{g['esg_distant']['mean_sharpe']:.3f}, Welch p = {st['sharpe_ttest']['p_value']:.4f}), total return "
        f"({g['esg_close']['mean_total_return']*100:.1f}% vs. {g['esg_distant']['mean_total_return']*100:.1f}%), and maximum drawdown "
        f"({g['esg_close']['mean_max_drawdown']*100:.1f}% vs. {g['esg_distant']['mean_max_drawdown']*100:.1f}%). Meanwhile, the {g['price_only']['count']} "
        f"pairs selected by formation-year cointegration (Price-Only, 2018 p &lt; 0.05) achieve the lowest breakdown rate "
        f"({g['price_only']['mean_breakdown_rate']*100:.2f}%) and highest return correlation ({g['price_only']['mean_corr']:.3f}), confirming "
        "that ESG similarity works best alongside statistical cointegration rather than replacing it.",
        s_body,
    ))

    cmp_rows = [
        ["Group", "Pairs", "ESG Gap", "Corr", "Breakdown Rate", "Total Return", "Sharpe", "Max DD"],
        ["ESG-Close (≤ 6.75)", str(g["esg_close"]["count"]), f"{g['esg_close']['mean_esg_gap']:.2f}", f"{g['esg_close']['mean_corr']:.3f}", f"{g['esg_close']['mean_breakdown_rate']*100:.2f}%", f"{g['esg_close']['mean_total_return']*100:.1f}%", f"{g['esg_close']['mean_sharpe']:.3f}", f"{g['esg_close']['mean_max_drawdown']*100:.1f}%"],
        ["ESG-Distant (&gt; 6.75)", str(g["esg_distant"]["count"]), f"{g['esg_distant']['mean_esg_gap']:.2f}", f"{g['esg_distant']['mean_corr']:.3f}", f"{g['esg_distant']['mean_breakdown_rate']*100:.2f}%", f"{g['esg_distant']['mean_total_return']*100:.1f}%", f"{g['esg_distant']['mean_sharpe']:.3f}", f"{g['esg_distant']['mean_max_drawdown']*100:.1f}%"],
        ["Price-Only (p&lt;0.05)", str(g["price_only"]["count"]), f"{g['price_only']['mean_esg_gap']:.2f}", f"{g['price_only']['mean_corr']:.3f}", f"{g['price_only']['mean_breakdown_rate']*100:.2f}%", f"{g['price_only']['mean_total_return']*100:.1f}%", f"{g['price_only']['mean_sharpe']:.3f}", f"{g['price_only']['mean_max_drawdown']*100:.1f}%"],
        ["All Intra-Sector", str(g["all_pairs"]["count"]), f"{g['all_pairs']['mean_esg_gap']:.2f}", f"{g['all_pairs']['mean_corr']:.3f}", f"{g['all_pairs']['mean_breakdown_rate']*100:.2f}%", f"{g['all_pairs']['mean_total_return']*100:.1f}%", f"{g['all_pairs']['mean_sharpe']:.3f}", f"{g['all_pairs']['mean_max_drawdown']*100:.1f}%"],
    ]
    cmp_tbl = make_table(cmp_rows, [3.3 * cm, 1.1 * cm, 1.7 * cm, 1.4 * cm, 2.5 * cm, 2.1 * cm, 1.9 * cm, 2.2 * cm], first_col_bold=True)
    story.append(cmp_tbl)
    story.append(Paragraph("Table 3: Aggregate comparison across 84 S&amp;P 500 intra-sector pairs (2018–2026, 252d rolling window, 5 bps cost).", s_cap))
    story.append(RLImage(str(figs["fig2"]), width=16.0 * cm, height=5.8 * cm))
    story.append(Paragraph("Figure 2: Group-level breakdown rate, out-of-sample Sharpe ratio, and maximum drawdown.", s_cap))

    story.append(Paragraph("4.2 Sector Heterogeneity &amp; Case Study", s_h2))
    story.append(Paragraph(
        "Disaggregating by sector (Figure 3) reveals strong domain differences. Across all four sectors, ESG-Close pairs consistently show "
        f"lower rolling breakdown rates than ESG-Distant peers—most visibly in <b>Energy</b> ({e_g['esg_close']['mean_breakdown_rate']*100:.1f}% "
        f"vs. {e_g['esg_distant']['mean_breakdown_rate']*100:.1f}%, Welch p = {e_t:.4f}). In <b>Utilities</b>, ESG-Close pairs turn net profitable "
        f"(mean Sharpe = {u_g['esg_close']['mean_sharpe']:+.3f}, mean return = {u_g['esg_close']['mean_total_return']*100:+.1f}%) while "
        f"ESG-Distant pairs lose money (mean Sharpe = {u_g['esg_distant']['mean_sharpe']:+.3f}, return = {u_g['esg_distant']['mean_total_return']*100:+.1f}%). "
        f"Figure 4 illustrates Utilities pair <b>DUK/AEP</b> (ESG-Close, gap = 4.2, breakdown = {pair_close['summary']['breakdown_rate']*100:.1f}%, "
        f"Sharpe = {pair_close['summary']['sharpe']:.2f}, Max DD = {pair_close['summary']['max_drawdown']*100:.1f}%) versus <b>NEE/SO</b> "
        f"(ESG-Distant, gap = 13.6, breakdown = {pair_dist['summary']['breakdown_rate']*100:.1f}%, Sharpe = {pair_dist['summary']['sharpe']:.2f}, "
        f"Max DD = {pair_dist['summary']['max_drawdown']*100:.1f}%).",
        s_body,
    ))
    story.append(RLImage(str(figs["fig3"]), width=16.0 * cm, height=5.7 * cm))
    story.append(Paragraph("Figure 3: Sector-level rolling breakdown rate and mean Sharpe ratio.", s_cap))
    story.append(RLImage(str(figs["fig4"]), width=15.8 * cm, height=9.8 * cm))
    story.append(Paragraph("Figure 4: Case study comparing Utilities ESG-Close (DUK/AEP) vs. ESG-Distant (NEE/SO) over 2018–2026.", s_cap))

    story.append(Paragraph("4.3 Research Contributions, Managerial Implications &amp; Limitations", s_h2))
    impl_tbl = make_table([
        ["Research Contributions", "Managerial Implications"],
        ["Tests intra-sector ESG similarity using simple, transparent metrics (return correlation, rolling Engle-Granger breakdown, Welch t-test, Pearson r).", "Use ESG risk distance as a quick pre-trade filter alongside price cointegration before sizing pairs."],
        ["Provides a reproducible, zero-lookahead Python + Flask REST API benchmark linking Sustainalytics scores to market-neutral stat-arb.", "Prioritize ESG alignment in regulated/transition sectors (Utilities, Energy) where structural divergence hits hardest."],
        ["Demonstrates that ESG filtering improves co-movement and cuts average drawdown without adding black-box model complexity.", "Monitor rolling 252d cointegration p-values and ESG score gaps continuously as an interpretable risk-off trigger."],
    ], [8.1 * cm, 8.1 * cm])
    story.append(impl_tbl)
    story.append(Paragraph("Table 4: Summary of expected research contributions and managerial implications.", s_cap))

    story.append(Paragraph(
        "<b>Limitations &amp; Full-Thesis Roadmap:</b> This 28-equity prototype uses static point-in-time Sustainalytics ESG scores, limiting "
        "statistical power (n = 84) so pooled Welch t-tests remain directional rather than significant at 5%. Scaling to full S&amp;P 500 "
        "constituents with time-varying historical ESG panels (Refinitiv/MSCI) and simple stop-loss rules is the natural next step.",
        s_body,
    ))

    # Chapter 5
    story.append(KeepTogether([
        Paragraph("Chapter 5. Conclusion", s_h1),
        Paragraph(
            "This study examined whether ESG risk similarity improves the cointegration stability and risk-adjusted performance of intra-sector "
            f"pairs trading. Across 84 S&amp;P 500 pairs over 2018–2026 via a lightweight Python engine and Flask API, ESG-Close pairs showed "
            f"higher return correlation ({g['esg_close']['mean_corr']:.3f} vs. {g['esg_distant']['mean_corr']:.3f}), lower breakdown rates "
            f"({g['esg_close']['mean_breakdown_rate']*100:.2f}% vs. {g['esg_distant']['mean_breakdown_rate']*100:.2f}%, Welch p = "
            f"{st['breakdown_rate_ttest']['p_value']:.4f}), better mean Sharpe ({g['esg_close']['mean_sharpe']:.3f} vs. "
            f"{g['esg_distant']['mean_sharpe']:.3f}), and milder drawdowns ({g['esg_close']['mean_max_drawdown']*100:.1f}% vs. "
            f"{g['esg_distant']['mean_max_drawdown']*100:.1f}%). Combined with standard cointegration screening, ESG similarity provides an "
            "accessible, non-over-engineered safeguard against structural divergence.",
            s_body,
        ),
    ]))

    # References
    story.append(PageBreak())
    story.append(Paragraph("References", s_h1))
    refs = [
        "Avramov, D., Cheng, S., Lioui, A., & Tarelli, A. (2022). Sustainable investing with ESG rating uncertainty. Journal of Financial Economics, 145(2), 642–664.",
        "Berg, F., Kölbel, J. F., & Rigobon, R. (2022). Aggregate confusion: The divergence of ESG ratings. Review of Finance, 26(6), 1315–1344.",
        "Clegg, M., & Krauss, C. (2018). Pairs trading with partial cointegration. Quantitative Finance, 18(1), 121–138.",
        "Do, B., & Faff, R. (2010). Does simple pairs trading still work? Financial Analysts Journal, 66(4), 83–95.",
        "Engle, R. F., & Granger, C. W. J. (1987). Co-integration and error correction: Representation, estimation, and testing. Econometrica, 55(2), 251–276.",
        "Friede, G., Busch, T., & Bassen, A. (2015). ESG and financial performance: Aggregated evidence from more than 2000 empirical studies. Journal of Sustainable Finance & Investment, 5(4), 210–233.",
        "Gatev, E., Goetzmann, W. N., & Rouwenhorst, K. G. (2006). Pairs trading: Performance of a relative-value arbitrage rule. Review of Financial Studies, 19(3), 797–827.",
        "Johansen, S. (1991). Estimation and hypothesis testing of cointegration vectors in Gaussian vector autoregressive models. Econometrica, 59(6), 1551–1580.",
        "Krauss, C. (2017). Statistical arbitrage pairs trading strategies: Review and outlook. Journal of Economic Surveys, 31(2), 513–545.",
        "Krink, T., & Paterlini, S. (2011). Multiobjective optimization using differential evolution for real-world portfolio optimization. Computational Management Science, 8(1–2), 157–179.",
        "Pástor, L., Stambaugh, R. F., &amp; Taylor, L. A. (2021). Sustainable investing in equilibrium. Journal of Financial Economics, 142(2), 550–571.",
        "Pedersen, L. H., Fitzgibbons, S., & Pomorski, L. (2021). Responsible investing: The ESG-efficient frontier. Journal of Financial Economics, 142(2), 572–597.",
        "Vidyamurthy, G. (2004). Pairs Trading: Quantitative Methods and Analysis. John Wiley & Sons.",
    ]
    for r in refs:
        story.append(Paragraph(r, s_ref))

    doc.build(story, onFirstPage=add_header_footer, onLaterPages=add_header_footer)
    return pdf_path


def _add_rect(slide, left, top, width, height, fill_rgb, border_rgb=None, border_pt=0):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_rgb
    if border_rgb and border_pt > 0:
        shape.line.color.rgb = border_rgb
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()
    return shape


def _add_text(slide, left, top, width, height, text, font_size=14, bold=False, color=TEXT_RGB, align=PP_ALIGN.LEFT, font_name="Calibri"):
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.05)
    tf.margin_right = Inches(0.05)
    tf.margin_top = Inches(0.03)
    tf.margin_bottom = Inches(0.03)
    for idx, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(4)
        run = p.add_run()
        run.text = line
        run.font.name = font_name
        run.font.size = Pt(font_size)
        run.font.bold = bold
        run.font.color.rgb = color
    return tb


def _add_header_and_page_num(slide, section_tag: str, title: str, page_num: int):
    bg = slide.background
    bg.fill.solid()
    bg.fill.fore_color.rgb = BG_RGB
    _add_rect(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.10), GOLD_RGB)
    _add_text(slide, Inches(0.65), Inches(0.24), Inches(9.5), Inches(0.32), section_tag.upper(), font_size=11, bold=True, color=GOLD_RGB)
    _add_text(slide, Inches(0.65), Inches(0.52), Inches(12.0), Inches(0.55), title, font_size=24, bold=True, color=NAVY_RGB, font_name="Cambria")
    _add_rect(slide, Inches(0.65), Inches(1.12), Inches(12.03), Inches(0.03), ICE_RGB)
    # Page number on every slide (mandatory per PDF Slide 10/11)
    _add_text(slide, Inches(12.1), Inches(7.08), Inches(0.8), Inches(0.3), str(page_num), font_size=11, bold=True, color=SLATE_RGB, align=PP_ALIGN.RIGHT)
    _add_text(slide, Inches(0.65), Inches(7.08), Inches(9.0), Inches(0.3), "Sustainability & ESG Data Analytics (Fall 2026) | Axel Bauer (411480091)", font_size=10, color=SLATE_RGB)


def _add_cover_or_closing(prs, is_closing: bool, page_num: int, cover_img: Path):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg = slide.background
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY_RGB
    if cover_img.exists():
        slide.shapes.add_picture(str(cover_img), Inches(8.1), Inches(0.25), height=Inches(5.8))
    _add_rect(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.12), GOLD_RGB)

    if is_closing:
        _add_rect(slide, Inches(0.7), Inches(0.42), Inches(5.6), Inches(0.55), GOLD_RGB)
        _add_text(slide, Inches(0.8), Inches(0.48), Inches(5.4), Inches(0.45), "Thanks for listening!  Q&A", font_size=22, bold=True, color=NAVY_RGB, align=PP_ALIGN.CENTER, font_name="Cambria")
        top_offset = 1.15
    else:
        top_offset = 0.65

    _add_text(slide, Inches(0.7), Inches(top_offset), Inches(6.8), Inches(0.4), "Sustainability and ESG Data Analytics — Final Individual Report", font_size=14, bold=True, color=ICE_RGB)
    _add_text(slide, Inches(0.7), Inches(top_offset + 0.48), Inches(6.6), Inches(1.45), "ESG-Filtered Pairs Trading:\nA Cointegration Stability Study", font_size=31, bold=True, color=WHITE_RGB, font_name="Cambria")
    _add_text(slide, Inches(0.7), Inches(top_offset + 2.05), Inches(6.3), Inches(0.7), "Do same-sector equities with similar ESG risk scores exhibit more durable cointegration and better risk-adjusted returns?", font_size=13, color=ICE_RGB)

    # Photo frame box
    _add_rect(slide, Inches(0.7), Inches(4.15), Inches(1.55), Inches(1.85), NAVY2_RGB, border_rgb=GOLD_RGB, border_pt=1.5)
    _add_text(slide, Inches(0.72), Inches(4.82), Inches(1.5), Inches(0.6), "Presenter\nPhoto", font_size=11, color=ICE_RGB, align=PP_ALIGN.CENTER)

    meta = (
        "Presenter: Axel BAUER (411480091)\n"
        "Affiliation: ESILV Paris (Exchange) / NTPU\n"
        "Instructor: Min-Yuh Day, Ph.D.\n"
        "Date: 2026/12/03\n"
        "Website: https://github.com/AxelBcode/ESG-Pair-Trading"
    )
    _add_text(slide, Inches(2.45), Inches(4.18), Inches(5.2), Inches(1.85), meta, font_size=12.5, color=WHITE_RGB)

    _add_rect(slide, Inches(0.7), Inches(6.22), Inches(11.9), Inches(0.62), NAVY2_RGB, border_rgb=GOLD_RGB, border_pt=1.0)
    _add_text(slide, Inches(0.85), Inches(6.32), Inches(11.6), Inches(0.45), "Keywords: Pairs Trading  •  Statistical Arbitrage  •  Cointegration  •  ESG Screening  •  Quantitative Trading", font_size=12, bold=True, color=GOLD_RGB)
    _add_text(slide, Inches(12.1), Inches(7.05), Inches(0.8), Inches(0.3), str(page_num), font_size=11, bold=True, color=ICE_RGB, align=PP_ALIGN.RIGHT)


def _add_table(slide, left, top, width, height, data: list[list[str]], col_widths: list[float]):
    tbl_shape = slide.shapes.add_table(len(data), len(data[0]), left, top, width, height)
    tbl = tbl_shape.table
    for i, cw in enumerate(col_widths):
        tbl.columns[i].width = Inches(cw)
    for r_idx, row in enumerate(data):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            cell.fill.fore_color.rgb = NAVY_RGB if r_idx == 0 else (WHITE_RGB if r_idx % 2 == 1 else BG_RGB)
            p = cell.text_frame.paragraphs[0]
            p.text = val
            p.font.name = "Calibri"
            p.font.size = Pt(12 if r_idx == 0 else 11.5)
            p.font.bold = (r_idx == 0 or c_idx == 0)
            p.font.color.rgb = WHITE_RGB if r_idx == 0 else TEXT_RGB
    return tbl_shape


def build_slides(u: pd.DataFrame, all_cmp: dict, by_sector: dict, pair_close: dict, pair_dist: dict, figs: dict[str, Path]) -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    cover_img = FIG_DIR / "cover_visual.png"
    g = all_cmp["groups"]
    st = all_cmp["stats_tests"]
    hv = all_cmp["hypothesis_verdict"]
    e_t = by_sector["Energy"]["stats_tests"]["breakdown_rate_ttest"]["p_value"]
    u_g = by_sector["Utilities"]["groups"]
    s_g = by_sector["Consumer Staples"]["groups"]
    it_g = by_sector["Information Technology"]["groups"]
    e_g = by_sector["Energy"]["groups"]

    # Slide 1: Cover
    _add_cover_or_closing(prs, is_closing=False, page_num=1, cover_img=cover_img)

    # Slide 2: Outline
    s = prs.slides.add_slide(blank)
    _add_header_and_page_num(s, "Presentation Roadmap", "Outline — Final Individual Report", 2)
    chapters = [
        ("Chapter 1", "Introduction", "Research background, cointegration breakdown motivation, research objective & hypotheses."),
        ("Chapter 2", "Literature Review", "Statistical arbitrage, structural breaks, ESG risk pricing & comparative research gap."),
        ("Chapter 3", "Research Method", "28-stock S&P 500 universe, return correlation, 252d rolling Engle-Granger, Welch t-test & Flask API."),
        ("Chapter 4", "Expected & Prototype Results", "Empirical validation across 84 pairs (2018–2026), sector heterogeneity & managerial implications."),
    ]
    for i, (ch, ttl, desc) in enumerate(chapters):
        col = i % 2
        row = i // 2
        x = Inches(0.8 + col * 6.0)
        y = Inches(1.75 + row * 2.45)
        _add_rect(s, x, y, Inches(5.65), Inches(2.1), WHITE_RGB, border_rgb=NAVY_RGB, border_pt=1.2)
        _add_rect(s, x, y, Inches(5.65), Inches(0.45), NAVY_RGB)
        _add_text(s, x + Inches(0.15), y + Inches(0.06), Inches(5.3), Inches(0.35), f"{ch}: {ttl}", font_size=15, bold=True, color=GOLD_RGB)
        _add_text(s, x + Inches(0.15), y + Inches(0.6), Inches(5.3), Inches(1.3), desc, font_size=13.5, color=TEXT_RGB)

    # Slide 3: 1.1 Research Background
    s = prs.slides.add_slide(blank)
    _add_header_and_page_num(s, "Chapter 1 · Introduction", "1.1 Research Background: Market-Neutral Pairs Trading", 3)
    _add_rect(s, Inches(0.65), Inches(1.45), Inches(5.5), Inches(5.15), WHITE_RGB, border_rgb=ICE_RGB, border_pt=1.2)
    _add_text(
        s,
        Inches(0.9),
        Inches(1.65),
        Inches(5.0),
        Inches(4.7),
        "• Pairs trading matches two economically linked stocks (same sector) whose log-prices share a long-run cointegration equilibrium.\n\n"
        "• When the spread S_t = ln(P_A) - α - β·ln(P_B) diverges beyond ±2σ, traders go long the underpriced stock and short the overpriced peer.\n\n"
        "• Neutralizing broad market beta makes returns depend on mean reversion rather than market direction.\n\n"
        "• Classic example: PepsiCo (PEP) vs. Coca-Cola (KO) in Consumer Staples.",
        font_size=14,
        color=TEXT_RGB,
    )
    pep_img = ROOT / "assets" / "Slide2_Real_Stocks_PEP_KO_Spread.png"
    if pep_img.exists():
        s.shapes.add_picture(str(pep_img), Inches(6.4), Inches(1.55), width=Inches(6.25))

    # Slide 4: 1.2 Research Motivation
    s = prs.slides.add_slide(blank)
    _add_header_and_page_num(s, "Chapter 1 · Introduction", "1.2 Research Motivation: Cointegration Breakdown Risk", 4)
    _add_rect(s, Inches(0.65), Inches(1.55), Inches(5.75), Inches(5.0), WHITE_RGB, border_rgb=RED_RGB, border_pt=1.5)
    _add_text(s, Inches(0.9), Inches(1.75), Inches(5.2), Inches(0.45), "The Known Failure Mode", font_size=18, bold=True, color=RED_RGB)
    _add_text(
        s,
        Inches(0.9),
        Inches(2.35),
        Inches(5.2),
        Inches(3.9),
        "• Cointegrated pairs can permanently diverge after an idiosyncratic shock (environmental scandal, stranded-asset write-down, governance crisis).\n\n"
        "• Price-only filters and coarse sector labels miss asymmetric non-financial risk exposures inside the same industry.",
        font_size=14.5,
        color=TEXT_RGB,
    )
    _add_rect(s, Inches(6.9), Inches(1.55), Inches(5.75), Inches(5.0), WHITE_RGB, border_rgb=GREEN_RGB, border_pt=1.5)
    _add_text(s, Inches(7.15), Inches(1.75), Inches(5.2), Inches(0.45), "The ESG Similarity Hypothesis", font_size=18, bold=True, color=GREEN_RGB)
    _add_text(
        s,
        Inches(7.15),
        Inches(2.35),
        Inches(5.2),
        Inches(3.9),
        "• Two same-sector firms with similar Sustainalytics ESG Risk scores share exposure to the same climate, regulatory, and transition shocks.\n\n"
        "• Example in Utilities: NEE (25.0) & DUK (27.2) vs. SO (38.6, Kemper coal cost overrun).\n\n"
        "• Filtering out ESG-distant pairs should reduce structural breakdown.",
        font_size=14.5,
        color=TEXT_RGB,
    )

    # Slide 5: 1.3 Research Objective & Hypotheses
    s = prs.slides.add_slide(blank)
    _add_header_and_page_num(s, "Chapter 1 · Introduction", "1.3 Research Objective & Testable Hypotheses", 5)
    _add_rect(s, Inches(0.7), Inches(1.5), Inches(11.9), Inches(1.6), NAVY_RGB)
    _add_text(
        s,
        Inches(0.95),
        Inches(1.68),
        Inches(11.4),
        Inches(1.3),
        "Research Question: Do same-sector stock pairs with similar ESG risk scores exhibit (a) more stable cointegration over time, and (b) superior risk-adjusted trading performance than ESG-distant or price-only pairs?",
        font_size=16.5,
        bold=True,
        color=WHITE_RGB,
    )
    _add_rect(s, Inches(0.7), Inches(3.45), Inches(5.7), Inches(3.15), WHITE_RGB, border_rgb=NAVY_RGB, border_pt=1.2)
    _add_text(s, Inches(0.95), Inches(3.65), Inches(5.2), Inches(0.4), "H1 — Cointegration Stability", font_size=17, bold=True, color=NAVY_RGB)
    _add_text(s, Inches(0.95), Inches(4.2), Inches(5.2), Inches(2.1), "ESG-Close pairs exhibit a significantly lower 252-day rolling Engle-Granger breakdown rate (% of windows with p ≥ 0.05) than ESG-Distant pairs.", font_size=14.5, color=TEXT_RGB)
    _add_rect(s, Inches(6.9), Inches(3.45), Inches(5.7), Inches(3.15), WHITE_RGB, border_rgb=GOLD_RGB, border_pt=1.2)
    _add_text(s, Inches(7.15), Inches(3.65), Inches(5.2), Inches(0.4), "H2 — Risk-Adjusted Performance", font_size=17, bold=True, color=NAVY_RGB)
    _add_text(s, Inches(7.15), Inches(4.2), Inches(5.2), Inches(2.1), "ESG-Close pairs achieve higher out-of-sample Sharpe ratios and shallower maximum drawdowns under a causal z-score strategy (5 bps cost).", font_size=14.5, color=TEXT_RGB)

    # Slide 6: 2.1 Literature Review Table
    s = prs.slides.add_slide(blank)
    _add_header_and_page_num(s, "Chapter 2 · Literature Review", "2.1 Key Theories & Related Work", 6)
    _add_table(
        s,
        Inches(0.65),
        Inches(1.5),
        Inches(12.0),
        Inches(5.0),
        [
            ["Research Stream", "Key Findings", "Representative References"],
            ["Distance & Cointegration Pairs", "Formalized I(1) equilibrium spreads & error-correction arbitrage; statistical convergence dominates random spreads.", "Engle & Granger (1987); Johansen (1991); Vidyamurthy (2004); Gatev et al. (2006)"],
            ["Breakdown & Tail Losses", "Documented declining naive pairs alpha due to non-convergence and structural breaks; highlighted drawdown control.", "Do & Faff (2010); Krink & Paterlini (2011); Krauss (2017); Clegg & Krauss (2018)"],
            ["ESG Risk & Asset Pricing", "Linked ESG profiles to systematic transition risk, resilience, and investor demand; noted ESG rating divergence noise.", "Friede et al. (2015); Pástor et al. (2021); Pedersen et al. (2021); Berg et al. (2022)"],
        ],
        [2.9, 5.6, 3.5],
    )

    # Slide 7: 2.2 Research Gap
    s = prs.slides.add_slide(blank)
    _add_header_and_page_num(s, "Chapter 2 · Literature Review", "2.2 Identified Research Gap & Study Positioning", 7)
    _add_table(
        s,
        Inches(0.65),
        Inches(1.55),
        Inches(12.0),
        Inches(4.85),
        [
            ["Dimension", "Prior Literature Limitation", "This Study's Contribution"],
            ["ESG Factor Usage", "Mostly long-only factor tilts, exclusions, or directional ESG momentum.", "Applies ESG risk similarity to market-neutral pairs selection."],
            ["Pair Filtering", "Relies on GICS sector + historical price distance or static cointegration.", "Combines intra-sector pairing with Sustainalytics ESG gap screening."],
            ["Validation & Tooling", "Often reports full-sample statistics or static scripts.", "Zero-lookahead causal backtest + open-source Flask API & dashboard."],
        ],
        [2.6, 4.7, 4.7],
    )

    # Slide 8: 3.1 Research Method — Pipeline & Dataset
    s = prs.slides.add_slide(blank)
    _add_header_and_page_num(s, "Chapter 3 · Research Method", "3.1 Data Universe & Four-Stage Analytical Pipeline", 8)
    _add_text(
        s,
        Inches(0.65),
        Inches(1.3),
        Inches(12.0),
        Inches(0.85),
        "28 S&P 500 equities across 4 sectors (Utilities, Consumer Staples, Energy, Information Technology) → 84 intra-sector pairs over 2018–2026 (2,493 daily Yahoo Finance observations, 2017 warm-up).",
        font_size=13.5,
        bold=True,
        color=NAVY_RGB,
    )
    s.shapes.add_picture(str(figs["fig1"]), Inches(0.8), Inches(2.15), width=Inches(11.7))

    # Slide 9: 3.2 Simple Statistical Specification
    s = prs.slides.add_slide(blank)
    _add_header_and_page_num(s, "Chapter 3 · Research Method", "3.2 Simple Statistics & Rolling Cointegration Stability", 9)
    _add_rect(s, Inches(0.65), Inches(1.45), Inches(12.0), Inches(1.35), WHITE_RGB, border_rgb=NAVY_RGB, border_pt=1.2)
    _add_text(s, Inches(0.9), Inches(1.6), Inches(11.5), Inches(1.05), "1. Daily Return Correlation & Log-Spread:   r = corr(R_A, R_B)  and  S_t = ln(P_A,t) − α − β · ln(P_B,t)\n2. Engle-Granger Test (1-lag ADF):   H0 (no cointegration) rejected if MacKinnon p < 0.05.", font_size=14, color=TEXT_RGB)
    _add_rect(s, Inches(0.65), Inches(3.05), Inches(12.0), Inches(3.55), WHITE_RGB, border_rgb=GOLD_RGB, border_pt=1.2)
    _add_text(s, Inches(0.9), Inches(3.25), Inches(11.5), Inches(0.45), "Rolling Stability, Group Split & Hypothesis Tests", font_size=17, bold=True, color=NAVY_RGB)
    _add_text(
        s,
        Inches(0.9),
        Inches(3.8),
        Inches(11.5),
        Inches(2.5),
        "• Rolling Window: 252 trading days (1 year), stepped every 42 trading days across 2018–2026.\n"
        "• Breakdown Rate = proportion of rolling windows where cointegration fails (p ≥ 0.05).\n"
        f"• ESG Groups: Split at median intra-sector ESG gap ({all_cmp['params']['esg_threshold']:.2f} pts) into ESG-Close vs. ESG-Distant.\n"
        "• Price-Only Baseline: Pairs passing formation-year cointegration (2018 EG p < 0.05) regardless of ESG gap.\n"
        "• Hypothesis Testing: Two-sided Welch's t-test (group means) + Pearson correlation (ESG gap vs. metric).",
        font_size=14,
        color=TEXT_RGB,
    )

    # Slide 10: 3.3 Causal Strategy & Flask API
    s = prs.slides.add_slide(blank)
    _add_header_and_page_num(s, "Chapter 3 · Research Method", "3.3 Causal Backtest Rules & Flask REST API Architecture", 10)
    _add_rect(s, Inches(0.65), Inches(1.5), Inches(5.8), Inches(5.05), WHITE_RGB, border_rgb=NAVY_RGB, border_pt=1.2)
    _add_text(s, Inches(0.9), Inches(1.7), Inches(5.3), Inches(0.45), "Zero-Lookahead Z-Score Execution", font_size=17, bold=True, color=NAVY_RGB)
    _add_text(
        s,
        Inches(0.9),
        Inches(2.25),
        Inches(5.3),
        Inches(4.0),
        "• Causal z_t = (S_t − μ_{t−1}) / σ_{t−1} using trailing 60-day spread statistics shifted by 1 day.\n\n"
        "• Entry: z_t > +2.0 (Short A / Long β·B) or z_t < −2.0 (Long A / Short β·B).\n\n"
        "• Exit: Close to flat when |z_t| < 0.5.\n\n"
        "• Transaction Cost: 5 bps per leg (10 bps per spread trade).",
        font_size=14,
        color=TEXT_RGB,
    )
    _add_rect(s, Inches(6.85), Inches(1.5), Inches(5.8), Inches(5.05), WHITE_RGB, border_rgb=GOLD_RGB, border_pt=1.2)
    _add_text(s, Inches(7.1), Inches(1.7), Inches(5.3), Inches(0.45), "Flask API & Interactive Dashboard", font_size=17, bold=True, color=NAVY_RGB)
    _add_text(
        s,
        Inches(7.1),
        Inches(2.25),
        Inches(5.3),
        Inches(4.0),
        "• GET / — Single-page pipeline dashboard (Chart.js).\n\n"
        "• GET /api/universe — 28-stock Sustainalytics universe.\n\n"
        "• GET /api/compare — Group stats, Welch t-test, Pearson r & pairs.\n\n"
        "• GET /api/pair — Rolling p-values, z-score & equity curve.\n\n"
        "• POST /api/upload-esg — Custom CSV universe upload.",
        font_size=13.5,
        color=TEXT_RGB,
    )

    # Slide 11: 4.1 Expected & Prototype Results — Group Comparison
    s = prs.slides.add_slide(blank)
    _add_header_and_page_num(s, "Chapter 4 · Expected & Prototype Results", "4.1 Empirical Group Comparison (84 Pairs, 2018–2026)", 11)
    _add_table(
        s,
        Inches(0.65),
        Inches(1.24),
        Inches(12.0),
        Inches(1.75),
        [
            ["Group", "Pairs", "ESG Gap", "Mean Corr", "Breakdown Rate", "Mean Sharpe", "Max Drawdown"],
            ["ESG-Close (≤ 6.75)", str(g["esg_close"]["count"]), f"{g['esg_close']['mean_esg_gap']:.2f}", f"{g['esg_close']['mean_corr']:.3f}", f"{g['esg_close']['mean_breakdown_rate']*100:.2f}%", f"{g['esg_close']['mean_sharpe']:.3f}", f"{g['esg_close']['mean_max_drawdown']*100:.1f}%"],
            ["ESG-Distant (> 6.75)", str(g["esg_distant"]["count"]), f"{g['esg_distant']['mean_esg_gap']:.2f}", f"{g['esg_distant']['mean_corr']:.3f}", f"{g['esg_distant']['mean_breakdown_rate']*100:.2f}%", f"{g['esg_distant']['mean_sharpe']:.3f}", f"{g['esg_distant']['mean_max_drawdown']*100:.1f}%"],
            ["Price-Only (p<0.05)", str(g["price_only"]["count"]), f"{g['price_only']['mean_esg_gap']:.2f}", f"{g['price_only']['mean_corr']:.3f}", f"{g['price_only']['mean_breakdown_rate']*100:.2f}%", f"{g['price_only']['mean_sharpe']:.3f}", f"{g['price_only']['mean_max_drawdown']*100:.1f}%"],
        ],
        [2.6, 0.9, 1.5, 1.5, 1.9, 1.8, 1.8],
    )
    s.shapes.add_picture(str(figs["fig2"]), Inches(1.4), Inches(3.15), height=Inches(3.8))

    # Slide 12: 4.2 Sector Heterogeneity & Case Study
    s = prs.slides.add_slide(blank)
    _add_header_and_page_num(s, "Chapter 4 · Expected & Prototype Results", "4.2 Sector Evidence & Utilities Case Study (DUK/AEP vs. NEE/SO)", 12)
    s.shapes.add_picture(str(figs["fig4"]), Inches(0.65), Inches(1.35), width=Inches(8.1))
    _add_rect(s, Inches(8.95), Inches(1.35), Inches(3.75), Inches(5.35), WHITE_RGB, border_rgb=NAVY_RGB, border_pt=1.2)
    _add_text(s, Inches(9.15), Inches(1.55), Inches(3.35), Inches(0.45), "Key Empirical Takeaways", font_size=16, bold=True, color=NAVY_RGB)
    _add_text(
        s,
        Inches(9.15),
        Inches(2.1),
        Inches(3.35),
        Inches(4.4),
        f"• Overall stability: ESG-Close has higher corr ({g['esg_close']['mean_corr']:.2f} vs. {g['esg_distant']['mean_corr']:.2f}) & lower breakdown ({g['esg_close']['mean_breakdown_rate']*100:.1f}% vs. {g['esg_distant']['mean_breakdown_rate']*100:.1f}%, Welch p={st['breakdown_rate_ttest']['p_value']:.3f}).\n\n"
        f"• Energy & Utilities: Energy shows widest gap ({e_g['esg_close']['mean_breakdown_rate']*100:.1f}% vs. {e_g['esg_distant']['mean_breakdown_rate']*100:.1f}%, p={e_t:.3f}); Utilities ESG-Close turns net profitable (+{u_g['esg_close']['mean_sharpe']:.3f} vs. {u_g['esg_distant']['mean_sharpe']:.3f}).\n\n"
        f"• Case study: DUK/AEP (Sharpe {pair_close['summary']['sharpe']:+.2f}, DD {pair_close['summary']['max_drawdown']*100:.1f}%) vs. NEE/SO (Sharpe {pair_dist['summary']['sharpe']:+.2f}, DD {pair_dist['summary']['max_drawdown']*100:.1f}%).",
        font_size=12.5,
        color=TEXT_RGB,
    )

    # Slide 13: 4.3 Contributions & Managerial Implications
    s = prs.slides.add_slide(blank)
    _add_header_and_page_num(s, "Chapter 4 · Expected & Prototype Results", "4.3 Research Contributions & Managerial Implications", 13)
    _add_table(
        s,
        Inches(0.65),
        Inches(1.55),
        Inches(12.0),
        Inches(4.9),
        [
            ["Expected Research Contributions", "Managerial Implications for Practitioners"],
            ["First systematic test linking intra-sector ESG risk distance to rolling cointegration durability.", "Add ESG risk-gap screening before allocating capital to statistical arbitrage pairs."],
            ["Demonstrates sector-specific effect sizes (strongest in Energy & Utilities transition peers).", "Prioritize ESG alignment in carbon-sensitive and regulated industries."],
            ["Open-source reproducible Python engine & Flask REST API with custom CSV upload.", "Track rolling 252d p-values and ESG divergence as automated risk-off triggers."],
        ],
        [6.0, 6.0],
    )

    # Slide 14: References
    s = prs.slides.add_slide(blank)
    _add_header_and_page_num(s, "Bibliography", "References", 14)
    _add_rect(s, Inches(0.65), Inches(1.4), Inches(12.0), Inches(5.4), WHITE_RGB, border_rgb=ICE_RGB, border_pt=1.2)
    refs_short = (
        "1. Avramov, D., Cheng, S., Lioui, A., & Tarelli, A. (2022). Sustainable investing with ESG rating uncertainty. J. Financial Economics, 145(2), 642–664.\n"
        "2. Berg, F., Kölbel, J. F., & Rigobon, R. (2022). Aggregate confusion: The divergence of ESG ratings. Review of Finance, 26(6), 1315–1344.\n"
        "3. Clegg, M., & Krauss, C. (2018). Pairs trading with partial cointegration. Quantitative Finance, 18(1), 121–138.\n"
        "4. Do, B., & Faff, R. (2010). Does simple pairs trading still work? Financial Analysts Journal, 66(4), 83–95.\n"
        "5. Engle, R. F., & Granger, C. W. J. (1987). Co-integration and error correction. Econometrica, 55(2), 251–276.\n"
        "6. Friede, G., Busch, T., & Bassen, A. (2015). ESG and financial performance: Aggregated evidence. J. Sustainable Finance & Investment, 5(4), 210–233.\n"
        "7. Gatev, E., Goetzmann, W. N., & Rouwenhorst, K. G. (2006). Pairs trading: Performance of a relative-value arbitrage rule. Rev. Financial Studies, 19(3), 797–827.\n"
        "8. Johansen, S. (1991). Estimation and hypothesis testing of cointegration vectors. Econometrica, 59(6), 1551–1580.\n"
        "9. Krauss, C. (2017). Statistical arbitrage pairs trading strategies: Review and outlook. J. Economic Surveys, 31(2), 513–545.\n"
        "10. Krink, T., & Paterlini, S. (2011). Multiobjective optimization using differential evolution. Computational Management Science, 8(1–2), 157–179.\n"
        "11. Pástor, L., Stambaugh, R. F., & Taylor, L. A. (2021). Sustainable investing in equilibrium. J. Financial Economics, 142(2), 550–571.\n"
        "12. Pedersen, L. H., Fitzgibbons, S., & Pomorski, L. (2021). Responsible investing: The ESG-efficient frontier. J. Financial Economics, 142(2), 572–597.\n"
        "13. Vidyamurthy, G. (2004). Pairs Trading: Quantitative Methods and Analysis. John Wiley & Sons."
    )
    _add_text(s, Inches(0.85), Inches(1.52), Inches(11.6), Inches(5.15), refs_short, font_size=11.5, color=TEXT_RGB)

    # Slide 15: Closing Q&A (repeating all 8 cover metadata items per PDF Slide 11)
    _add_cover_or_closing(prs, is_closing=True, page_num=15, cover_img=cover_img)

    pptx_path = REPORT_DIR / "411480091_Axel-BAUER_ESG-Pair-Trading_Final-Individual-Slides.pptx"
    prs.save(str(pptx_path))
    return pptx_path


if __name__ == "__main__":
    u, all_cmp, by_sector, pair_close, pair_dist = compute_all_empirical_data()
    figs = generate_figures(u, all_cmp, by_sector, pair_close, pair_dist)
    pdf_path = build_written_report(u, all_cmp, by_sector, pair_close, pair_dist, figs)
    pptx_path = build_slides(u, all_cmp, by_sector, pair_close, pair_dist, figs)
    print("Generated figures:", [str(v) for v in figs.values()])
    print("Generated PDF:", pdf_path)
    print("Generated PPTX:", pptx_path)
