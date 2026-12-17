"""Reconciliations: pipeline movement bridge, closed-won vs Finance quota, row counts."""
from __future__ import annotations

import pandas as pd

from .config import (
    BRIDGE_TOLERANCE,
    QUARANTINE_FAIL_PCT,
    QUARANTINE_WARN_PCT,
    QUOTA_UNMATCHED_FAIL_PCT,
    QUOTA_UNMATCHED_WARN_PCT,
)
from .model import Model

BRIDGE_ORDER = [
    "Opening open pipeline",
    "New opportunities",
    "Closed Won",
    "Closed Lost",
    "Amount changes",
    "Reopened",
    "Released from quarantine",
    "Moved to quarantine",
    "Removed from export",
    "Expected closing pipeline",
    "Actual closing pipeline",
    "Difference",
]


def pipeline_bridge(prior: Model | None, current: Model, prior_raw_ids: set | None,
                    current_raw_ids: set) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Week-over-week bridge of total open pipeline (Amount).

    Every opportunity that is open in either snapshot is classified into exactly one
    movement. The expected closing (opening + movements) is compared with the closing
    pipeline computed independently from the current model; the difference must be 0.
    Slipped / pulled-in deals stay in the pipeline, so they are shown as memo lines.
    """
    cur_all = current.fact.set_index("opportunity_id")
    # independent closing total from every model row; classification uses one row per Id,
    # so a duplicated or otherwise unexplained model row shows up as a non-zero difference
    cur_open_total = float(cur_all.loc[cur_all.status == "Open", "amount"].sum())
    cur = cur_all[~cur_all.index.duplicated()]
    if prior is None:
        bridge = pd.DataFrame([dict(line="Actual closing pipeline", count=int((cur.status == "Open").sum()),
                                    amount=cur_open_total)])
        return bridge, pd.DataFrame(), dict(status="N/A", detail="No prior snapshot available", difference=None)

    pri = prior.fact.set_index("opportunity_id")
    pri = pri[~pri.index.duplicated()]
    pri_open = pri[pri.status == "Open"]
    cur_open = cur[cur.status == "Open"]
    n_cur_open_rows = int((cur_all.status == "Open").sum())
    ids = pri_open.index.union(cur_open.index)
    rows = []
    for oid in ids:
        p_open = oid in pri_open.index
        c_in = oid in cur.index
        c_open = oid in cur_open.index
        pa = float(pri_open.at[oid, "amount"]) if p_open else 0.0
        ca = float(cur.at[oid, "amount"]) if c_in else 0.0
        if p_open and c_open:
            cat = "Amount changes"
            delta = ca - pa
        elif p_open and c_in:
            cat = "Closed Won" if cur.at[oid, "status"] == "Won" else "Closed Lost"
            delta = -pa
        elif p_open:
            cat = "Moved to quarantine" if oid in current_raw_ids else "Removed from export"
            delta = -pa
        else:  # open now, not open in prior model
            if oid in pri.index:
                cat = "Reopened"
            elif prior_raw_ids is not None and oid in prior_raw_ids:
                cat = "Released from quarantine"
            else:
                cat = "New opportunities"
            delta = ca
        slipped = (p_open and c_open and pd.notna(cur.at[oid, "close_date"]) and pd.notna(pri_open.at[oid, "close_date"])
                   and cur.at[oid, "close_date"] > pri_open.at[oid, "close_date"])
        pulled = (p_open and c_open and pd.notna(cur.at[oid, "close_date"]) and pd.notna(pri_open.at[oid, "close_date"])
                  and cur.at[oid, "close_date"] < pri_open.at[oid, "close_date"])
        rows.append(dict(opportunity_id=oid, movement=cat, prior_amount=pa if p_open else None,
                         current_amount=ca if c_in else None, delta=delta,
                         slipped=bool(slipped), pulled_in=bool(pulled),
                         prior_close_date=pri_open.at[oid, "close_date"] if p_open else pd.NaT,
                         current_close_date=cur.at[oid, "close_date"] if c_in else pd.NaT))
    detail = pd.DataFrame(rows)
    opening = float(pri_open.amount.sum())
    lines = [dict(line="Opening open pipeline", count=len(pri_open), amount=opening)]
    for cat in BRIDGE_ORDER[1:9]:
        d = detail[detail.movement == cat]
        if cat == "Amount changes":
            d = d[d.delta != 0]
        lines.append(dict(line=cat, count=len(d), amount=float(d.delta.sum())))
    expected = opening + sum(l["amount"] for l in lines[1:])
    diff = round(cur_open_total - expected, 2)
    lines += [dict(line="Expected closing pipeline", count=None, amount=expected),
              dict(line="Actual closing pipeline", count=n_cur_open_rows, amount=cur_open_total),
              dict(line="Difference", count=None, amount=diff)]
    s = detail[detail.slipped]
    pi = detail[detail.pulled_in]
    lines += [dict(line="Memo: slipped (close date pushed out)", count=len(s), amount=float(s.current_amount.sum())),
              dict(line="Memo: pulled in (close date brought forward)", count=len(pi), amount=float(pi.current_amount.sum()))]
    bridge = pd.DataFrame(lines)
    status = "PASS" if abs(diff) <= BRIDGE_TOLERANCE else "FAIL"
    return bridge, detail, dict(status=status, detail=f"Opening {opening:,.0f} + movements = expected {expected:,.0f}; "
                                                       f"actual {cur_open_total:,.0f}; difference {diff:,.2f}",
                                difference=diff)


def quota_tieout(current: Model, quota_raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Closed Won by owner-month vs the Finance quota file."""
    f = current.fact
    q = current.quota
    months = set(q.month)
    won = f[(f.status == "Won") & f.close_month.isin(months)]
    won_om = won.groupby(["owner_id", "close_month"], dropna=False).amount.sum().reset_index() \
        .rename(columns={"close_month": "month", "amount": "closed_won"})
    t = won_om.merge(q[["owner_id", "month", "quota", "owner_name", "region"]], on=["owner_id", "month"], how="outer",
                     indicator=True)
    t["closed_won"] = t.closed_won.fillna(0.0)
    t["match"] = t._merge.map({"both": "matched", "left_only": "closed won without quota row",
                               "right_only": "quota without closed won"})
    t = t.drop(columns="_merge")
    unmatched = float(t.loc[t.match == "closed won without quota row", "closed_won"].sum())
    total_won = float(won.amount.sum())
    pct = 100 * unmatched / total_won if total_won else 0.0
    file_total = float(quota_raw.Quota_Amount.sum())
    model_total = float(q.quota.sum())
    excluded = float(quota_raw[~quota_raw.OwnerId.isin(set(current.users.Id)) | (quota_raw.Quota_Amount <= 0)]
                     .Quota_Amount.sum())
    control_diff = round(file_total - excluded - model_total, 2)
    status = "PASS"
    if pct > QUOTA_UNMATCHED_WARN_PCT or excluded > 0:
        status = "WARN"
    if pct > QUOTA_UNMATCHED_FAIL_PCT or abs(control_diff) > BRIDGE_TOLERANCE:
        status = "FAIL"
    info = dict(status=status, closed_won_in_quota_months=total_won, unmatched_closed_won=unmatched,
                unmatched_pct=round(pct, 2), quota_file_total=file_total, quota_excluded_unknown_owner=excluded,
                quota_model_total=model_total, control_difference=control_diff,
                unmatched_owner_months=int((t.match == "closed won without quota row").sum()),
                detail=f"{pct:.2f}% of closed won ({unmatched:,.0f}) has no quota row; "
                       f"quota file {file_total:,.0f} - excluded {excluded:,.0f} = model {model_total:,.0f} "
                       f"(diff {control_diff:,.2f})")
    return t.sort_values(["match", "owner_id", "month"]).reset_index(drop=True), info


def row_counts(current: Model) -> tuple[pd.DataFrame, dict]:
    rows = []
    for obj, c in current.counts.items():
        accounted = (c["model"] or 0) + c["duplicates_removed"] + c["quarantined"] + c.get("excluded_with_parent", 0)
        pct_q = 100 * c["quarantined"] / c["raw"] if c["raw"] else 0
        st = "PASS" if accounted == c["raw"] else "FAIL"
        if st == "PASS" and obj == "Opportunity":
            st = "FAIL" if pct_q > QUARANTINE_FAIL_PCT else ("WARN" if pct_q > QUARANTINE_WARN_PCT else "PASS")
        rows.append(dict(object=obj, raw_rows=c["raw"], duplicates_removed=c["duplicates_removed"],
                         quarantined=c["quarantined"], excluded_with_parent=c.get("excluded_with_parent", 0),
                         model_rows=c["model"], accounted=accounted, ties_out=accounted == c["raw"],
                         quarantined_pct=round(pct_q, 2), status=st))
    df = pd.DataFrame(rows)
    worst = "FAIL" if (df.status == "FAIL").any() else ("WARN" if (df.status == "WARN").any() else "PASS")
    return df, dict(status=worst, detail=f"{int(df.ties_out.sum())}/{len(df)} objects tie out raw -> model")


def overall_status(*statuses: str) -> str:
    s = [x for x in statuses if x in ("PASS", "WARN", "FAIL")]
    return "FAIL" if "FAIL" in s else ("WARN" if "WARN" in s else "PASS")
