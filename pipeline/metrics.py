"""Pipeline KPIs, breakdowns, trends and anomaly flags.

All definitions are documented in docs/business_rules.md.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import ANOMALY_Z, COVERAGE_TARGET, OPEN_STAGES, STALE_DAYS, STAGES
from .model import Model

AGE_BUCKETS = [(0, 15, "0-15"), (16, 30, "16-30"), (31, 60, "31-60"), (61, 90, "61-90"), (91, 10**6, "90+")]


def _safe_div(a, b):
    return float(a) / float(b) if b not in (0, 0.0) and pd.notna(b) else float("nan")


# --------------------------------------------------------------------------- core formulas
def win_rate(won: int, lost: int) -> float:
    """Win rate = won / (won + lost), by count of closed deals."""
    return _safe_div(won, won + lost)


def weighted_pipeline(amounts, probabilities) -> float:
    """Sum of Amount x stage probability."""
    return float((np.asarray(amounts, float) * np.asarray(probabilities, float) / 100.0).sum())


def coverage(open_pipeline_in_horizon: float, quota_in_horizon: float, won_in_horizon: float) -> float:
    """Open pipeline closing in the horizon / quota still to be achieved in it."""
    return _safe_div(open_pipeline_in_horizon, max(quota_in_horizon - won_in_horizon, 0.0))


def attainment(closed_won: float, quota: float) -> float:
    return _safe_div(closed_won, quota)


def stage_conversion(max_stage_reached: pd.Series, still_open_at_max: pd.Series) -> pd.DataFrame:
    """Stage-to-stage conversion.

    max_stage_reached: highest open-path stage order reached per opportunity (Closed Won = 5).
    still_open_at_max: True if the deal is still open and sitting in that stage (undecided).
    Conversion s->s+1 = deals reaching s+1 / deals that reached s and have left it.
    """
    rows = []
    for s in range(5):
        reached = (max_stage_reached >= s)
        nxt = (max_stage_reached >= s + 1)
        decided = reached & ~((max_stage_reached == s) & still_open_at_max)
        rows.append(dict(from_stage=STAGES[s], to_stage=STAGES[s + 1], reached=int(reached.sum()),
                         decided=int(decided.sum()), converted=int(nxt.sum()),
                         conversion=_safe_div(nxt.sum(), decided.sum())))
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- helpers
def _horizon(snap: pd.Timestamp):
    start = snap.to_period("M").to_timestamp()
    months = [start + pd.DateOffset(months=i) for i in range(3)]
    return months, months[-1] + pd.DateOffset(months=1)


def _quarter_bounds(snap: pd.Timestamp):
    q = snap.to_period("Q")
    return q.start_time.normalize(), (q.end_time + pd.Timedelta(days=1)).normalize(), str(q)


def _segment_kpis(f: pd.DataFrame, quota: pd.DataFrame, snap: pd.Timestamp) -> dict:
    open_ = f[f.status == "Open"]
    last12 = f[(f.close_date >= snap - pd.Timedelta(days=365)) & (f.close_date < snap) & f.is_closed]
    won12 = last12[last12.status == "Won"]
    months, h_end = _horizon(snap)
    pipe_h = open_[(open_.close_date >= months[0]) & (open_.close_date < h_end)].amount.sum()
    quota_h = quota[quota.month.isin(months)].quota.sum()
    won_h = f[(f.status == "Won") & (f.close_date >= months[0]) & (f.close_date < snap)].amount.sum()
    q_start, q_end, q_label = _quarter_bounds(snap)
    won_qtd = f[(f.status == "Won") & (f.close_date >= q_start) & (f.close_date < snap)].amount.sum()
    q_months = pd.date_range(q_start, periods=3, freq="MS")
    quota_q = quota[quota.month.isin(q_months)].quota.sum()
    in_q = open_[(open_.close_date >= snap.normalize()) & (open_.close_date < q_end)]
    commit = won_qtd + in_q[in_q.forecast_category == "Commit"].amount.sum()
    best = commit + in_q[in_q.forecast_category == "Best Case"].amount.sum()
    y_start = pd.Timestamp(year=snap.year, month=1, day=1)
    won_ytd = f[(f.status == "Won") & (f.close_date >= y_start) & (f.close_date < snap)].amount.sum()
    quota_ytd = quota[(quota.month >= y_start) & (quota.month <= snap)].quota.sum()
    stale = open_[(snap - open_.last_activity_date.fillna(open_.created_date)).dt.days > STALE_DAYS]
    new7 = f[(f.created_date >= snap - pd.Timedelta(days=7)) & (f.created_date < snap)]
    return dict(
        open_pipeline=float(open_.amount.sum()),
        open_deals=int(len(open_)),
        weighted_pipeline=weighted_pipeline(open_.amount, open_.probability),
        win_rate_12m=win_rate((last12.status == "Won").sum(), (last12.status == "Lost").sum()),
        win_rate_amount_12m=_safe_div(won12.amount.sum(), last12.amount.sum()),
        avg_deal_size_12m=float(won12.amount.mean()) if len(won12) else float("nan"),
        avg_cycle_days_12m=float(won12.cycle_days.astype(float).mean()) if len(won12) else float("nan"),
        closed_won_12m=float(won12.amount.sum()),
        coverage_horizon=f"{months[0]:%b %Y}-{months[-1]:%b %Y}",
        pipeline_in_horizon=float(pipe_h),
        quota_in_horizon=float(quota_h),
        won_in_horizon=float(won_h),
        coverage=coverage(pipe_h, quota_h, won_h),
        quarter=q_label,
        closed_won_qtd=float(won_qtd),
        quota_quarter=float(quota_q),
        attainment_qtd=attainment(won_qtd, quota_q),
        closed_won_ytd=float(won_ytd),
        quota_ytd=float(quota_ytd),
        attainment_ytd=attainment(won_ytd, quota_ytd),
        forecast_commit=float(commit),
        forecast_best_case=float(best),
        forecast_commit_pct=attainment(commit, quota_q),
        forecast_best_case_pct=attainment(best, quota_q),
        new_pipeline_7d=float(new7.amount.sum()),
        new_deals_7d=int(len(new7)),
        stale_deals=int(len(stale)),
        stale_amount=float(stale.amount.sum()),
    )


def _slipped_7d(hist: pd.DataFrame, f: pd.DataFrame, snap: pd.Timestamp) -> pd.DataFrame:
    h = hist.sort_values(["opportunity_id", "changed_at"])
    h = h.assign(prev_close=h.groupby("opportunity_id").close_date.shift())
    s = h[(h.changed_date >= snap - pd.Timedelta(days=7)) & (h.changed_date < snap)
          & h.prev_close.notna() & (h.close_date > h.prev_close) & (h.current_status == "Open")]
    s = s.groupby("opportunity_id").agg(prev_close=("prev_close", "first"), new_close=("close_date", "last")).reset_index()
    return s.merge(f[["opportunity_id", "owner_name", "region", "amount", "stage", "account_name"]], on="opportunity_id")


def _conversion(model: Model, snap: pd.Timestamp, f: pd.DataFrame | None = None) -> pd.DataFrame:
    f = model.fact if f is None else f
    cohort = f[f.created_date >= snap - pd.Timedelta(days=365)]
    h = model.history[model.history.opportunity_id.isin(cohort.opportunity_id) & (model.history.stage_order <= 5)]
    mx = h.groupby("opportunity_id").stage_order.max().reindex(cohort.opportunity_id).fillna(0)
    still_open = (cohort.set_index("opportunity_id").status == "Open").reindex(mx.index)
    return stage_conversion(mx, still_open)


def _ageing(f: pd.DataFrame) -> pd.DataFrame:
    o = f[f.status == "Open"].copy()
    o["age_bucket"] = pd.cut(o.days_in_stage, [-1] + [b[1] for b in AGE_BUCKETS], labels=[b[2] for b in AGE_BUCKETS])
    t = o.pivot_table(index="stage", columns="age_bucket", values="amount", aggfunc="count", observed=False, fill_value=0)
    return t.reindex(OPEN_STAGES).fillna(0).astype(int)


def _weekly(f: pd.DataFrame, snap: pd.Timestamp, weeks: int = 52) -> pd.DataFrame:
    start = snap - pd.Timedelta(weeks=weeks)
    idx = pd.date_range(start, periods=weeks, freq="7D")

    def wk(d):
        return start + ((d - start) // pd.Timedelta(days=7)) * pd.Timedelta(days=7)

    c = f[(f.created_date >= start) & (f.created_date < snap)]
    new = c.groupby(wk(c.created_date)).amount.sum().reindex(idx, fill_value=0)
    cl = f[f.is_closed & (f.close_date >= start) & (f.close_date < snap)]
    won_amt = cl[cl.status == "Won"].groupby(wk(cl[cl.status == "Won"].close_date)).amount.sum().reindex(idx, fill_value=0)
    won_n = cl[cl.status == "Won"].groupby(wk(cl[cl.status == "Won"].close_date)).size().reindex(idx, fill_value=0)
    cl_n = cl.groupby(wk(cl.close_date)).size().reindex(idx, fill_value=0)
    df = pd.DataFrame({"week_start": idx, "new_pipeline": new.values, "closed_won": won_amt.values,
                       "closed_deals": cl_n.values, "won_deals": won_n.values})
    df["win_rate"] = df.won_deals / df.closed_deals.replace(0, np.nan)
    for col in ["new_pipeline", "closed_won", "win_rate"]:
        delta = df[col].diff()
        sd = delta.shift(1).rolling(12, min_periods=8).std()
        mu = delta.shift(1).rolling(12, min_periods=8).mean()
        df[f"{col}_wow_z"] = (delta - mu) / sd
        df[f"{col}_anomaly"] = df[f"{col}_wow_z"].abs() > ANOMALY_Z
    return df


def _monthly(f: pd.DataFrame, quota: pd.DataFrame, snap: pd.Timestamp, by: str | None = None) -> pd.DataFrame:
    keys = ["close_month"] + ([by] if by else [])
    cl = f[f.is_closed & (f.close_date < snap) & (f.close_month >= pd.Timestamp("2025-01-01"))]
    g = cl.groupby(keys).agg(won=("is_won", "sum"), closed=("is_won", "size")).reset_index()
    w = cl[cl.is_won].groupby(keys).amount.sum().rename("closed_won").reset_index()
    g = g.merge(w, on=keys, how="left").fillna({"closed_won": 0})
    qk = ["month"] + ([by] if by else [])
    q = quota.groupby(qk).quota.sum().reset_index().rename(columns={"month": "close_month"})
    g = g.merge(q, on=keys, how="outer").fillna({"won": 0, "closed": 0, "closed_won": 0})
    g = g[g.close_month <= snap]
    g["win_rate"] = g.won / g.closed.replace(0, np.nan)
    g["attainment"] = g.closed_won / g.quota
    return g.sort_values(keys).reset_index(drop=True)


def _breakdown(f: pd.DataFrame, quota: pd.DataFrame, snap: pd.Timestamp, dim: str) -> pd.DataFrame:
    rows = []
    for key, g in f.groupby(dim):
        qd = quota[quota[dim] == key] if dim in quota.columns else quota.iloc[0:0]
        k = _segment_kpis(g, qd, snap)
        k[dim] = key
        rows.append(k)
    cols = [dim, "open_pipeline", "open_deals", "weighted_pipeline", "win_rate_12m", "avg_deal_size_12m",
            "avg_cycle_days_12m", "closed_won_qtd", "quota_quarter", "attainment_qtd", "coverage",
            "new_pipeline_7d", "stale_deals"]
    if dim not in quota.columns:
        cols = [c for c in cols if c not in ("quota_quarter", "attainment_qtd", "coverage")]
    return pd.DataFrame(rows)[cols].sort_values("open_pipeline", ascending=False).reset_index(drop=True)


def compute(model: Model, pursuit_on: bool = True) -> dict:
    snap = pd.Timestamp(model.snapshot)
    f, q = model.fact, model.quota
    kpis = _segment_kpis(f, q, snap)
    slipped = _slipped_7d(model.history, f, snap)
    kpis["slipped_deals_7d"] = int(len(slipped))
    kpis["slipped_amount_7d"] = float(slipped.amount.sum())
    p = model.pursuit
    pb = p[(p.Bid_Decision__c == "Bid") & p.status.isin(["Won", "Lost"])]
    kpis["pursuit_count"] = int(len(p))
    kpis["pursuit_win_rate"] = win_rate((pb.status == "Won").sum(), (pb.status == "Lost").sum())
    nb = f[f.status.isin(["Won", "Lost"]) & ~f.opportunity_id.isin(p.opportunity_id)
           & (f.amount >= p.amount.min() if len(p) else True)]
    kpis["non_pursuit_win_rate_same_size"] = win_rate((nb.status == "Won").sum(), (nb.status == "Lost").sum())
    kpis["snapshot"] = model.snapshot
    kpis["coverage_target"] = COVERAGE_TARGET

    by_stage = (f[f.status == "Open"].groupby("stage")
                .agg(deals=("amount", "size"), amount=("amount", "sum"), weighted=("weighted_amount", "sum"))
                .reindex(OPEN_STAGES).fillna(0).reset_index())
    by_stage_region = (f[f.status == "Open"].pivot_table(index="stage", columns="region", values="amount",
                                                         aggfunc="sum", fill_value=0).reindex(OPEN_STAGES).fillna(0))
    weekly = _weekly(f, snap)
    out = dict(
        kpis=kpis,
        by_stage=by_stage,
        by_stage_region=by_stage_region,
        by_region=_breakdown(f, q, snap, "region"),
        by_owner=_breakdown(f, q, snap, "owner_name"),
        by_industry=_breakdown(f, q, snap, "industry"),
        by_lead_source=_breakdown(f, q, snap, "lead_source"),
        conversion=_conversion(model, snap),
        ageing=_ageing(f),
        weekly=weekly,
        monthly=_monthly(f, q, snap),
        monthly_region=_monthly(f, q, snap, "region"),
        slipped=slipped,
    )
    # per-region pieces for the dashboard filter
    out["region_views"] = {}
    for r in sorted(f.region.unique()):
        fr = f[f.region == r]
        qr = q[q.region == r]
        sub = Model(model.snapshot, fr, model.history[model.history.region == r], model.pursuit, qr, model.users)
        out["region_views"][r] = dict(
            kpis=_segment_kpis(fr, qr, snap),
            by_stage=(fr[fr.status == "Open"].groupby("stage").agg(deals=("amount", "size"), amount=("amount", "sum"),
                                                                   weighted=("weighted_amount", "sum"))
                      .reindex(OPEN_STAGES).fillna(0).reset_index()),
            conversion=_conversion(sub, snap, fr),
            ageing=_ageing(fr),
            monthly=_monthly(fr, qr, snap),
        )
    return out
