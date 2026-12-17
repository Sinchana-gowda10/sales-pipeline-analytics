"""Build the static GitHub Pages dashboard (site/index.html + plotly.js)."""
from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

import pandas as pd
import plotly

from .config import COVERAGE_TARGET, OPEN_STAGES

TEMPLATE = Path(__file__).parent / "templates" / "dashboard.html"


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, float):
        return None if math.isnan(o) or math.isinf(o) else round(o, 4)
    if isinstance(o, pd.Timestamp):
        return o.strftime("%Y-%m-%d")
    if hasattr(o, "item"):
        return _clean(o.item())
    return o


def _view(v: dict, snapshot: str) -> dict:
    k = v["kpis"]
    mo = v["monthly"]
    month0 = pd.Timestamp(snapshot).to_period("M").to_timestamp()
    mo = mo[mo.close_month < month0]  # complete months only
    ag = v["ageing"]
    conv = v["conversion"]
    return dict(
        kpis={kk: k[kk] for kk in ["open_pipeline", "open_deals", "weighted_pipeline", "coverage", "coverage_horizon",
                                   "win_rate_12m", "attainment_qtd", "closed_won_qtd", "quota_quarter", "quarter",
                                   "avg_deal_size_12m", "avg_cycle_days_12m", "forecast_commit_pct",
                                   "forecast_best_case_pct", "stale_deals", "new_pipeline_7d"]},
        by_stage=dict(stage=list(v["by_stage"].stage), amount=list(v["by_stage"].amount),
                      deals=list(v["by_stage"].deals), weighted=list(v["by_stage"].weighted)),
        funnel=dict(stage=[conv.from_stage.iloc[0]] + list(conv.to_stage),
                    reached=[int(conv.reached.iloc[0])] + list(conv.converted),
                    conversion=[None] + list(conv.conversion)),
        ageing=dict(stages=list(ag.index), buckets=[str(c) for c in ag.columns], values=ag.values.tolist()),
        monthly=dict(month=[d.strftime("%Y-%m") for d in mo.close_month], win_rate=list(mo.win_rate),
                     closed_won=list(mo.closed_won), quota=list(mo.quota), attainment=list(mo.attainment)),
    )


def build(site_dir: Path, snapshot: str, m: dict, insights: list[dict], val_summary: pd.DataFrame,
          exceptions: pd.DataFrame, recon: dict, kpi_history: pd.DataFrame) -> Path:
    site_dir = Path(site_dir)
    (site_dir / "assets").mkdir(parents=True, exist_ok=True)
    src = Path(plotly.__file__).parent / "package_data" / "plotly.min.js"
    shutil.copy2(src, site_dir / "assets" / "plotly.min.js")

    views = {"All": _view(m, snapshot)}
    for r, v in m["region_views"].items():
        if r != "Unassigned":
            views[r] = _view(v, snapshot)
    mr = m["monthly_region"]
    mr = mr[mr.close_month < pd.Timestamp(snapshot).to_period("M").to_timestamp()]
    exc = exceptions.groupby(["rule_id", "rule_name", "severity", "region"]).size().rename("n").reset_index()
    data = dict(
        snapshot=snapshot,
        coverage_target=COVERAGE_TARGET,
        regions=[r for r in views if r != "All"],
        views=views,
        monthly_region={r: dict(month=[d.strftime("%Y-%m") for d in g.close_month], win_rate=list(g.win_rate),
                                attainment=list(g.attainment))
                        for r, g in mr.groupby("region") if r != "Unassigned"},
        exceptions=exc.to_dict(orient="records"),
        rules=val_summary[["rule_id", "rule_name", "severity", "description", "exceptions", "status"]].to_dict(orient="records"),
        insights=insights,
        recon={k: (v if isinstance(v, str) else {kk: vv for kk, vv in v.items() if kk in ("status", "detail")})
               for k, v in recon.items()},
        history=kpi_history.to_dict(orient="records"),
        stages=OPEN_STAGES,
    )
    html = TEMPLATE.read_text(encoding="utf-8").replace("/*__DATA__*/null", json.dumps(_clean(data)))
    out = site_dir / "index.html"
    out.write_text(html, encoding="utf-8")
    (site_dir / ".nojekyll").write_text("", encoding="utf-8")
    return out
