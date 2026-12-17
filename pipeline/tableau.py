"""Flattened, analysis-ready extracts for Tableau Public (web authoring)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .model import Model

PIPE_COLS = [
    "record_type", "snapshot_date", "opportunity_id", "opportunity_name", "account_id", "account_name", "industry",
    "billing_country", "owner_id", "owner_name", "region", "team", "stage", "stage_order", "status",
    "forecast_category", "lead_source", "opp_type", "amount", "probability", "weighted_amount", "created_date",
    "close_date", "close_month", "close_quarter", "stage_entered_date", "days_in_stage", "cycle_days", "age_days",
    "last_activity_date", "is_open", "is_closed", "is_won", "owner_month_quota", "quota_amount",
]


def build(model: Model, out_dir: Path) -> dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    f = model.fact.copy()
    f["record_type"] = "Opportunity"
    f["is_open"] = (f.status == "Open").astype(int)
    f["is_closed"] = f.is_closed.astype(int)
    f["is_won"] = f.is_won.astype(int)
    f["quota_amount"] = pd.NA
    # Quota rows let Tableau SUM([Quota Amount]) correctly next to opportunity amounts
    q = model.quota.copy()
    qr = pd.DataFrame({
        "record_type": "Quota", "snapshot_date": pd.Timestamp(model.snapshot), "owner_id": q.owner_id,
        "owner_name": q.owner_name, "region": q.region, "close_date": q.month, "close_month": q.month,
        "close_quarter": q.month.dt.year.astype(str) + "-Q" + q.month.dt.quarter.astype(str),
        "quota_amount": q.quota, "is_open": 0, "is_closed": 0, "is_won": 0,
    })
    team = f.drop_duplicates("owner_id").set_index("owner_id").team
    qr["team"] = qr.owner_id.map(team)
    t = pd.concat([f, qr], ignore_index=True)[PIPE_COLS]
    for c in ["stage_order", "probability", "days_in_stage", "cycle_days", "age_days"]:
        t[c] = pd.to_numeric(t[c]).round().astype("Int64")
    for c in ["snapshot_date", "created_date", "close_date", "close_month", "stage_entered_date", "last_activity_date"]:
        t[c] = pd.to_datetime(t[c]).dt.strftime("%Y-%m-%d")
    p1 = out_dir / "tableau_pipeline.csv"
    t.to_csv(p1, index=False, encoding="utf-8", lineterminator="\n")

    h = model.history.sort_values(["opportunity_id", "changed_at"]).copy()
    h["next_changed_at"] = h.groupby("opportunity_id").changed_at.shift(-1)
    h["days_to_next_change"] = (h.next_changed_at - h.changed_at).dt.total_seconds() / 86400
    h["is_stage_change"] = (h.stage != h.groupby("opportunity_id").stage.shift()).astype(int)
    h["snapshot_date"] = model.snapshot
    h["changed_date"] = h.changed_date.dt.strftime("%Y-%m-%d")
    h["changed_at"] = h.changed_at.dt.strftime("%Y-%m-%d %H:%M:%S")
    h["close_date"] = pd.to_datetime(h.close_date).dt.strftime("%Y-%m-%d")
    h["days_to_next_change"] = h.days_to_next_change.round(1)
    cols = ["snapshot_date", "opportunity_id", "stage", "stage_order", "is_stage_change", "amount", "probability",
            "close_date", "changed_at", "changed_date", "days_to_next_change", "owner_name", "region", "industry",
            "current_status"]
    p2 = out_dir / "tableau_stage_history.csv"
    h[cols].to_csv(p2, index=False, encoding="utf-8", lineterminator="\n")
    return {"pipeline": p1, "stage_history": p2}
