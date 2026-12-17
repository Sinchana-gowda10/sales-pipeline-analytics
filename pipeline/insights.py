"""Rule-based, plain-English weekly insights (deterministic, no LLM)."""
from __future__ import annotations

import math

import pandas as pd

from .config import COVERAGE_TARGET, STALE_DAYS


def money(x: float) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "n/a"
    sign = "-" if x < 0 else ""
    x = abs(x)
    if x >= 1e6:
        return f"{sign}${x / 1e6:.1f}M"
    if x >= 1e3:
        return f"{sign}${x / 1e3:.0f}K"
    return f"{sign}${x:.0f}"


def pct(x: float, digits: int = 0) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:.{digits}f}%"


def generate(m: dict, bridge: pd.DataFrame | None, val_summary: pd.DataFrame, max_items: int = 7) -> list[dict]:
    k = m["kpis"]
    out: list[dict] = []

    # 1. pipeline movement
    if bridge is not None and "Opening open pipeline" in set(bridge.line):
        b = bridge.set_index("line").amount
        opening, closing = b["Opening open pipeline"], b["Actual closing pipeline"]
        chg = (closing - opening) / opening if opening else 0
        out.append(dict(topic="Pipeline", severity="info" if chg >= 0 else "watch", text=(
            f"Open pipeline {'grew' if chg >= 0 else 'fell'} {abs(chg) * 100:.1f}% week over week to {money(closing)}: "
            f"{money(b['New opportunities'])} new, {money(-b['Closed Won'])} won and {money(-b['Closed Lost'])} lost.")))
    else:
        out.append(dict(topic="Pipeline", severity="info", text=(
            f"Open pipeline stands at {money(k['open_pipeline'])} across {k['open_deals']:,} deals "
            f"({money(k['weighted_pipeline'])} weighted).")))

    # 2. coverage by region
    reg = m["by_region"]
    reg = reg[reg.region != "Unassigned"].dropna(subset=["coverage"])
    if len(reg):
        lo = reg.sort_values("coverage").iloc[0]
        below = reg[reg.coverage < COVERAGE_TARGET]
        txt = (f"Pipeline coverage in {lo.region} is {lo.coverage:.1f}x of remaining quota for {k['coverage_horizon']} "
               f"(target {COVERAGE_TARGET:.0f}x)")
        txt += (f"; all {len(reg)} regions are below target." if len(below) == len(reg) and len(reg) > 1
                else f"; {len(below)} of {len(reg)} regions are below target." if len(below) > 1
                else ("; it is the only region below target." if len(below) == 1 else "; all regions meet target."))
        out.append(dict(topic="Coverage", severity="risk" if lo.coverage < COVERAGE_TARGET else "info", text=txt))

    # 3. attainment / forecast
    if not math.isnan(k["attainment_qtd"]):
        hi = reg.sort_values("attainment_qtd").iloc[-1] if len(reg) else None
        low = reg.sort_values("attainment_qtd").iloc[0] if len(reg) else None
        txt = (f"{k['quarter']} closed won is {money(k['closed_won_qtd'])}, {pct(k['attainment_qtd'])} of the quarter's "
               f"quota; commit forecast reaches {pct(k['forecast_commit_pct'])} and best case {pct(k['forecast_best_case_pct'])}.")
        if hi is not None:
            txt += f" {hi.region} leads at {pct(hi.attainment_qtd)}, {low.region} trails at {pct(low.attainment_qtd)}."
        out.append(dict(topic="Attainment", severity="risk" if k["forecast_best_case_pct"] < 1 else "info", text=txt))

    # 4. win rate trend (trailing 90 vs previous 90 days)
    w = m["weekly"]
    if len(w) >= 26:
        last, prev = w.iloc[-13:], w.iloc[-26:-13]
        wr_l = last.won_deals.sum() / max(1, last.closed_deals.sum())
        wr_p = prev.won_deals.sum() / max(1, prev.closed_deals.sum())
        diff = (wr_l - wr_p) * 100
        out.append(dict(topic="Win rate", severity="watch" if diff < -2 else "info", text=(
            f"Win rate over the last 13 weeks is {pct(wr_l)} vs {pct(wr_p)} in the prior 13 weeks "
            f"({diff:+.1f} pts); trailing-12-month win rate is {pct(k['win_rate_12m'])}.")))

    # 5. stage ageing / stale deals
    if k["stale_deals"]:
        out.append(dict(topic="Hygiene", severity="watch", text=(
            f"{k['stale_deals']} open deals worth {money(k['stale_amount'])} have had no activity for more than "
            f"{STALE_DAYS} days and should be reviewed or closed out.")))

    # 6. slipped deals
    s = m["slipped"]
    if len(s):
        top = s.groupby("owner_name").amount.sum().sort_values(ascending=False)
        out.append(dict(topic="Slippage", severity="watch", text=(
            f"{len(s)} deals ({money(s.amount.sum())}) pushed their close date out this week; "
            f"the largest share sits with {top.index[0]} ({money(top.iloc[0])}).")))

    # 7. anomalies in weekly series
    latest = w.iloc[-1]
    for col, label in [("new_pipeline", "New pipeline created"), ("closed_won", "Closed-won bookings")]:
        if bool(latest.get(f"{col}_anomaly", False)):
            out.append(dict(topic="Anomaly", severity="watch", text=(
                f"{label} in the week of {latest.week_start:%d %b} ({money(latest[col])}) moved more than 2 standard "
                f"deviations versus the trailing 12-week pattern (z = {latest[f'{col}_wow_z']:.1f}).")))
            break
    else:
        n_anom = int(w[["new_pipeline_anomaly", "closed_won_anomaly"]].any(axis=1).sum())
        if n_anom:
            last_a = w[w[["new_pipeline_anomaly", "closed_won_anomaly"]].any(axis=1)].iloc[-1]
            out.append(dict(topic="Anomaly", severity="info", text=(
                f"{n_anom} of the last 52 weeks had a week-over-week move above 2 standard deviations; "
                f"the most recent was the week of {last_a.week_start:%d %b %Y}.")))

    # 8. data quality
    blk = val_summary[val_summary.severity == "BLOCK"].exceptions.sum()
    wrn = val_summary[val_summary.severity == "WARN"]
    top = wrn.sort_values("exceptions", ascending=False).iloc[0]
    out.append(dict(topic="Data quality", severity="watch" if blk else "info", text=(
        f"Validation raised {int(blk)} blocking and {int(wrn.exceptions.sum())} warning exceptions; "
        f"the most frequent warning is {top.rule_name} ({int(top.exceptions)} records).")))

    if len(out) > max_items:
        info_anoms = [i for i, o in enumerate(out) if o["topic"] == "Anomaly" and o["severity"] == "info"]
        if info_anoms:
            out.pop(info_anoms[0])
    return out[:max_items]
