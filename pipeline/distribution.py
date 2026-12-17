"""Distribution package: PDF executive summary + ready-to-send e-mail draft (.eml/.txt)."""
from __future__ import annotations

import shutil
import textwrap
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

from .config import COMPANY, COVERAGE_TARGET, DISTRIBUTION_TO, OPEN_STAGES  # noqa: E402
from .insights import money, pct  # noqa: E402

REGION_COLORS = {"NA": "#257de0", "EMEA": "#f47230", "APAC": "#00b894", "LATAM": "#f2a600"}
STAGE_RAMP = ["#84b9f3", "#519ced", "#257de0", "#1b64be", "#0f4a96"]
INK, INK2, GRID = "#191919", "#666666", "#e7e7e7"
FROM_ADDR = "sales-analytics@northwind.example"


def _t(target, *args, **kw):
    """Text without matplotlib mathtext, so '$' renders literally."""
    return target.text(*args, parse_math=False, **kw)


def _style(ax):
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    for s in ["left", "bottom"]:
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def build_pdf(path: Path, snapshot: str, m: dict, insights: list[dict], recon: dict, val_summary: pd.DataFrame) -> Path:
    k = m["kpis"]
    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": INK})
    with PdfPages(path) as pdf:
        # ---------------- page 1: KPIs + insights
        fig = plt.figure(figsize=(8.27, 11.69))
        _t(fig, 0.06, 0.955, f"{COMPANY} - Weekly Sales Pipeline Summary", fontsize=17, weight="bold", color="#1F3A5F")
        _t(fig, 0.06, 0.935, f"Snapshot {snapshot}  |  Synthetic Salesforce-style data  |  Prepared by Sales Analytics & Insights",
                 fontsize=8.5, color=INK2)
        tiles = [
            ("Open pipeline", money(k["open_pipeline"]), f"{k['open_deals']:,} deals"),
            ("Weighted pipeline", money(k["weighted_pipeline"]), "stage probability"),
            ("Coverage", f"{k['coverage']:.1f}x", f"target {COVERAGE_TARGET:.0f}x, {k['coverage_horizon']}"),
            ("Win rate (12m)", pct(k["win_rate_12m"]), "closed deals by count"),
            (f"Attainment {k['quarter']}", pct(k["attainment_qtd"]), f"{money(k['closed_won_qtd'])} of {money(k['quota_quarter'])}"),
            ("Best-case forecast", pct(k["forecast_best_case_pct"]), f"commit {pct(k['forecast_commit_pct'])}"),
            ("Avg deal size (won)", money(k["avg_deal_size_12m"]), "trailing 12 months"),
            ("Avg sales cycle", f"{k['avg_cycle_days_12m']:.0f} days", "won deals, 12m"),
        ]
        for i, (lab, val, sub) in enumerate(tiles):
            col, row = i % 4, i // 4
            x, y = 0.06 + col * 0.225, 0.83 - row * 0.095
            fig.patches.append(plt.Rectangle((x, y), 0.205, 0.08, transform=fig.transFigure, facecolor="#f4f7fb",
                                             edgecolor="#d8e2ef", linewidth=0.8))
            _t(fig, x + 0.01, y + 0.058, lab, fontsize=8, color=INK2)
            _t(fig, x + 0.01, y + 0.027, val, fontsize=15, weight="bold", color=INK)
            _t(fig, x + 0.01, y + 0.009, sub, fontsize=6.8, color=INK2)
        y = 0.70
        _t(fig, 0.06, y, "This week's insights", fontsize=12.5, weight="bold", color="#1F3A5F")
        y -= 0.03
        for j, ins in enumerate(insights, start=1):
            wrapped = textwrap.wrap(f"{j}. {ins['text']}", 105)
            for ln in wrapped:
                _t(fig, 0.07, y, ln, fontsize=8.8, color=INK)
                y -= 0.019
            y -= 0.008
        y -= 0.015
        _t(fig, 0.06, y, "Data quality & reconciliation", fontsize=12.5, weight="bold", color="#1F3A5F")
        y -= 0.028
        blk = int(val_summary[val_summary.severity == "BLOCK"].exceptions.sum())
        wrn = int(val_summary[val_summary.severity == "WARN"].exceptions.sum())
        passed = int((val_summary.exceptions == 0).sum())
        dq = [
            f"Validation: {len(val_summary)} rules, {passed} passed clean; {blk} BLOCK exceptions (quarantined) and {wrn} WARN exceptions.",
            f"Pipeline bridge vs prior week: {recon['bridge']['status']} - {recon['bridge']['detail']}",
            f"Closed won vs Finance quota: {recon['quota']['status']} - {recon['quota']['detail']}",
            f"Row counts raw -> model: {recon['rows']['status']} - {recon['rows']['detail']}",
        ]
        for line in dq:
            for ln in textwrap.wrap(line, 110):
                _t(fig, 0.07, y, ln, fontsize=8.3, color=INK)
                y -= 0.018
            y -= 0.006
        _t(fig, 0.06, 0.03, "Full detail: Sales_Pipeline_Report (Excel) and exceptions file attached. Page 1 of 2.",
                 fontsize=7.5, color=INK2)
        pdf.savefig(fig)
        plt.close(fig)

        # ---------------- page 2: charts
        fig, axes = plt.subplots(2, 2, figsize=(8.27, 11.69))
        fig.subplots_adjust(left=0.2, right=0.95, top=0.9, bottom=0.08, hspace=0.38, wspace=0.32)
        _t(fig, 0.06, 0.95, "Pipeline charts", fontsize=15, weight="bold", color="#1F3A5F")

        ax = axes[0, 0]
        bs = m["by_stage"]
        ax.barh(bs.stage[::-1], bs.amount[::-1] / 1e6, color=STAGE_RAMP[::-1], height=0.6)
        for yy, v in enumerate(bs.amount[::-1] / 1e6):
            _t(ax, v, yy, f" ${v:.1f}M", va="center", fontsize=7.5, color=INK)
        ax.set_title("Open pipeline by stage ($M)", fontsize=10, loc="left", color=INK)
        _style(ax)
        ax.grid(axis="y", visible=False)
        ax.grid(axis="x", color=GRID, linewidth=0.6)

        ax = axes[0, 1]
        reg = m["by_region"][m["by_region"].region.isin(REGION_COLORS)].set_index("region").reindex(list(REGION_COLORS)).dropna(how="all")
        ax.bar(reg.index, reg.coverage, color=[REGION_COLORS[r] for r in reg.index], width=0.6)
        ax.axhline(COVERAGE_TARGET, color=INK2, linestyle="--", linewidth=1)
        _t(ax, len(reg) - 0.5, COVERAGE_TARGET, f"target {COVERAGE_TARGET:.0f}x", fontsize=7.5, color=INK2, ha="right", va="bottom")
        for xx, v in enumerate(reg.coverage):
            _t(ax, xx, v, f"{v:.1f}x", ha="center", va="bottom", fontsize=8)
        ax.set_title(f"Coverage by region ({k['coverage_horizon']})", fontsize=10, loc="left")
        _style(ax)

        ax = axes[1, 0]
        mr = m["monthly_region"]
        month0 = pd.Timestamp(snapshot).to_period("M").to_timestamp()
        mr = mr[(mr.close_month >= month0 - pd.DateOffset(months=12)) & (mr.close_month < month0)]
        for r, c in REGION_COLORS.items():
            d = mr[mr.region == r]
            if len(d):
                ax.plot(d.close_month, d.attainment * 100, color=c, linewidth=2, label=r)
                _t(ax, d.close_month.iloc[-1], d.attainment.iloc[-1] * 100, f" {r}", color=INK, fontsize=7, va="center")
        ax.axhline(100, color=INK2, linestyle="--", linewidth=1)
        ax.set_title("Monthly quota attainment by region (%), last 12 full months", fontsize=10, loc="left")
        ax.legend(fontsize=7, frameon=False, ncol=4, loc="upper left")
        ax.tick_params(axis="x", rotation=45)
        _style(ax)

        ax = axes[1, 1]
        mo = m["monthly"]
        mo = mo[(mo.close_month < month0) & mo.win_rate.notna()]
        ax.plot(mo.close_month, mo.win_rate * 100, color="#257de0", linewidth=2)
        ax.set_title("Monthly win rate (% of closed deals), full months", fontsize=10, loc="left")
        ax.set_ylim(0, max(40, float(mo.win_rate.max() * 110)))
        ax.tick_params(axis="x", rotation=45)
        _style(ax)
        _t(fig, 0.06, 0.03, "Page 2 of 2.", fontsize=7.5, color=INK2)
        pdf.savefig(fig)
        plt.close(fig)
    return path


def build_email(folder: Path, snapshot: str, m: dict, insights: list[dict], attachments: list[Path],
                recon_overall: str) -> tuple[Path, Path]:
    k = m["kpis"]
    subject = f"Weekly Sales Pipeline Report - snapshot {snapshot}"
    body = [
        "Hi all,",
        "",
        f"Please find this week's sales pipeline pack for {COMPANY} (snapshot {snapshot}).",
        "",
        "Headline KPIs",
        f"  - Open pipeline: {money(k['open_pipeline'])} ({k['open_deals']:,} deals); weighted {money(k['weighted_pipeline'])}",
        f"  - Coverage {k['coverage_horizon']}: {k['coverage']:.1f}x (target {COVERAGE_TARGET:.0f}x)",
        f"  - {k['quarter']} attainment: {pct(k['attainment_qtd'])} ({money(k['closed_won_qtd'])} of {money(k['quota_quarter'])});"
        f" best-case forecast {pct(k['forecast_best_case_pct'])}",
        f"  - Win rate (trailing 12m): {pct(k['win_rate_12m'])}; average deal {money(k['avg_deal_size_12m'])};"
        f" average cycle {k['avg_cycle_days_12m']:.0f} days",
        "",
        "Insights",
        *[f"  {i}. {x['text']}" for i, x in enumerate(insights, start=1)],
        "",
        f"Data checks: reconciliation status {recon_overall}. Record owners have been listed in the exceptions file;",
        "please action items assigned to your team before Thursday's forecast call.",
        "",
        "Attachments",
        *[f"  - {p.name}" for p in attachments],
        "",
        "Regards,",
        "Sales Analytics & Insights",
        "",
        "(Automatically generated draft - review before sending. Synthetic data.)",
    ]
    text = "\n".join(body) + "\n"
    folder = Path(folder)
    txt = folder / f"email_draft_{snapshot}.txt"
    txt.write_text(f"To: {DISTRIBUTION_TO}\nFrom: {FROM_ADDR}\nSubject: {subject}\n\n{text}", encoding="utf-8")
    msg = EmailMessage()
    msg["To"] = DISTRIBUTION_TO
    msg["From"] = FROM_ADDR
    msg["Subject"] = subject
    msg["Date"] = format_datetime(pd.Timestamp(snapshot).to_pydatetime().replace(hour=9))
    msg["X-Unsent"] = "1"  # opens as an editable draft in Outlook
    msg.set_content(text)
    ctypes = {".pdf": ("application", "pdf"),
              ".xlsx": ("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
              ".csv": ("text", "csv")}
    for p in attachments:
        mt, st = ctypes.get(p.suffix, ("application", "octet-stream"))
        msg.add_attachment(p.read_bytes(), maintype=mt, subtype=st, filename=p.name)
    eml = folder / f"email_draft_{snapshot}.eml"
    eml.write_bytes(bytes(msg))
    return eml, txt


def package(dist_dir: Path, snapshot: str, report_xlsx: Path, exceptions_xlsx: Path, exceptions_csv: Path,
            m: dict, insights: list[dict], recon: dict, val_summary: pd.DataFrame) -> dict[str, Path]:
    d = Path(dist_dir)
    d.mkdir(parents=True, exist_ok=True)
    rep = Path(shutil.copy2(report_xlsx, d / report_xlsx.name))
    exx = Path(shutil.copy2(exceptions_xlsx, d / exceptions_xlsx.name))
    exc = Path(shutil.copy2(exceptions_csv, d / exceptions_csv.name))
    pdf = build_pdf(d / f"Executive_Summary_{snapshot}.pdf", snapshot, m, insights, recon, val_summary)
    eml, txt = build_email(d, snapshot, m, insights, [pdf, rep, exx], recon["overall"])
    return {"report": rep, "exceptions_xlsx": exx, "exceptions_csv": exc, "pdf": pdf, "eml": eml, "txt": txt}
