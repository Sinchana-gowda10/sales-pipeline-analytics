"""Build the clean reporting model from standardised tables + validation results."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .config import SQL_DIR
from .validate import connect, quarantine_ids


@dataclass
class Model:
    snapshot: str
    fact: pd.DataFrame
    history: pd.DataFrame
    pursuit: pd.DataFrame
    quota: pd.DataFrame
    users: pd.DataFrame
    counts: dict = field(default_factory=dict)  # row-count lineage per object


def build_model(tables: dict[str, pd.DataFrame], exc: pd.DataFrame, snapshot: str) -> Model:
    q = quarantine_ids(exc)
    counts: dict[str, dict] = {}

    opp = tables["Opportunity"]
    raw_n = len(opp)
    dedup = opp.sort_values("LastModifiedDate", ascending=False, kind="stable").drop_duplicates("Id")
    dup_removed = raw_n - len(dedup)
    clean_opp = dedup[~dedup.Id.isin(q["Opportunity"])]
    counts["Opportunity"] = dict(raw=raw_n, duplicates_removed=dup_removed,
                                 quarantined=len(dedup) - len(clean_opp), model=len(clean_opp))

    hist = tables["OpportunityHistory"]
    h_ok = hist[hist.OpportunityId.isin(set(clean_opp.Id))]
    h_orphan = hist.OpportunityId.isin(q["OpportunityHistory"]).sum()
    counts["OpportunityHistory"] = dict(raw=len(hist), duplicates_removed=0,
                                        quarantined=int(h_orphan),
                                        excluded_with_parent=int(len(hist) - h_orphan - len(h_ok)),
                                        model=len(h_ok))

    pur = tables["Pursuit__c"]
    p_ok = pur[~pur.Id.isin(q["Pursuit__c"])]
    counts["Pursuit__c"] = dict(raw=len(pur), duplicates_removed=0, quarantined=len(pur) - len(p_ok), model=len(p_ok))

    model_tables = dict(tables)
    model_tables["Opportunity"] = clean_opp
    model_tables["OpportunityHistory"] = h_ok
    con = connect(model_tables, snapshot)
    fact = con.execute((SQL_DIR / "model" / "fact_opportunity.sql").read_text(encoding="utf-8")).df()
    con.register("_fact", fact)
    con.execute("CREATE TABLE fact_opportunity AS SELECT * FROM _fact")
    history = con.execute((SQL_DIR / "model" / "stage_history.sql").read_text(encoding="utf-8")).df()
    quota = con.execute((SQL_DIR / "model" / "quota_owner_month.sql").read_text(encoding="utf-8")).df()
    con.close()
    qr = tables["Quota"]
    q_valid = qr[qr.OwnerId.isin(set(tables["User"].Id)) & (qr.Quota_Amount > 0)]
    counts["Quota"] = dict(raw=len(qr), duplicates_removed=len(q_valid) - len(quota),
                           quarantined=len(qr) - len(q_valid), model=len(quota))
    counts["Account"] = dict(raw=len(tables["Account"]), duplicates_removed=0, quarantined=0,
                             model=len(tables["Account"]))

    for c in ["created_date", "close_date", "last_activity_date", "stage_entered_date", "close_month", "snapshot_date"]:
        fact[c] = pd.to_datetime(fact[c])
    history["changed_date"] = pd.to_datetime(history.changed_date)
    quota["month"] = pd.to_datetime(quota.month)

    pursuit = p_ok.merge(fact[["opportunity_id", "status", "amount", "region", "owner_name", "account_name"]],
                         left_on="Opportunity__c", right_on="opportunity_id", how="left")
    return Model(snapshot, fact, history, pursuit, quota, tables["User"], counts)
