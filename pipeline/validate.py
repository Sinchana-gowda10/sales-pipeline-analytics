"""Run the SQL validation rules (sql/validation/*.sql) with DuckDB."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import duckdb
import pandas as pd

from .config import LEAD_SOURCES, SQL_DIR, STAGE_FORECAST, STAGE_ORDER, STAGE_PROBABILITY

TABLE_MAP = {
    "account": "Account",
    "users": "User",
    "opportunity": "Opportunity",
    "opp_history": "OpportunityHistory",
    "pursuit": "Pursuit__c",
    "quota": "Quota",
}


@dataclass
class Rule:
    rule_id: str
    name: str
    object: str
    severity: str
    description: str
    action: str
    sql: str
    path: Path


def load_rules(folder: Path | None = None) -> list[Rule]:
    folder = Path(folder or SQL_DIR / "validation")
    rules = []
    for f in sorted(folder.glob("R*.sql")):
        text = f.read_text(encoding="utf-8")
        meta = dict(re.findall(r"^-- (\w+): (.*)$", text, flags=re.M))
        body = "\n".join(l for l in text.splitlines() if not l.startswith("--"))
        rules.append(Rule(meta["rule_id"], meta["name"], meta["object"], meta["severity"],
                          meta["description"], meta["action"], body, f))
    return rules


def stage_meta() -> pd.DataFrame:
    return pd.DataFrame({
        "stage": list(STAGE_ORDER),
        "stage_order": list(STAGE_ORDER.values()),
        "probability": [STAGE_PROBABILITY[s] for s in STAGE_ORDER],
        "forecast_category": [STAGE_FORECAST[s] for s in STAGE_ORDER],
        "is_closed": [s.startswith("Closed") for s in STAGE_ORDER],
        "is_won": [s == "Closed Won" for s in STAGE_ORDER],
    })


def connect(tables: dict[str, pd.DataFrame], snapshot: str) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    for sql_name, obj in TABLE_MAP.items():
        con.register(f"_{sql_name}", tables[obj])
        con.execute(f"CREATE TABLE {sql_name} AS SELECT * FROM _{sql_name}")
    con.register("_stage_meta", stage_meta())
    con.execute("CREATE TABLE stage_meta AS SELECT * FROM _stage_meta")
    con.register("_ls", pd.DataFrame({"lead_source": LEAD_SOURCES}))
    con.execute("CREATE TABLE lead_sources AS SELECT * FROM _ls")
    con.execute(f"CREATE TABLE params AS SELECT DATE '{snapshot}' AS snapshot_date")
    return con


def run_rules(tables: dict[str, pd.DataFrame], snapshot: str, rules: list[Rule] | None = None):
    """Return (exceptions dataframe, rule summary dataframe)."""
    rules = rules or load_rules()
    con = connect(tables, snapshot)
    frames, summary = [], []
    for r in rules:
        df = con.execute(r.sql).df()
        df = df.drop_duplicates(subset=["record_id"])
        df.insert(0, "rule_id", r.rule_id)
        df.insert(1, "rule_name", r.name)
        df.insert(2, "severity", r.severity)
        df.insert(3, "object", r.object)
        df["recommended_action"] = r.action
        frames.append(df)
        summary.append(dict(rule_id=r.rule_id, rule_name=r.name, object=r.object, severity=r.severity,
                            description=r.description, exceptions=len(df),
                            status="PASS" if len(df) == 0 else ("FAIL" if r.severity == "BLOCK" else "WARN")))
    con.close()
    cols = ["rule_id", "rule_name", "severity", "object", "record_id", "account_id", "owner_id",
            "issue_detail", "recommended_action"]
    exc = pd.concat(frames, ignore_index=True)[cols] if frames else pd.DataFrame(columns=cols)
    return exc, pd.DataFrame(summary)


def enrich(exc: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Add account name, owner name/region and an owner e-mail placeholder."""
    acc = tables["Account"].drop_duplicates("Id").set_index("Id")
    usr = tables["User"].drop_duplicates("Id").set_index("Id")
    opp = tables["Opportunity"].drop_duplicates("Id").set_index("Id")
    e = exc.copy()
    # fill owner/account from the opportunity or account when the rule did not return them
    miss_acc = e.account_id.isna() & e.record_id.isin(opp.index)
    e.loc[miss_acc, "account_id"] = e.loc[miss_acc, "record_id"].map(opp.AccountId)
    miss_own = e.owner_id.isna() & e.account_id.isin(acc.index)
    e.loc[miss_own, "owner_id"] = e.loc[miss_own, "account_id"].map(acc.OwnerId)
    e["account_name"] = e.account_id.map(acc.Name)
    e["owner_name"] = e.owner_id.map(usr.Name).fillna("Unassigned")
    region = e.owner_id.map(usr.Region__c)
    acc_owner_region = e.account_id.map(acc.OwnerId).map(usr.Region__c)
    e["region"] = region.fillna(acc_owner_region).fillna("Unassigned")
    slug = e.owner_name.str.lower().str.replace(" ", ".", regex=False)
    e["owner_email"] = slug.where(e.owner_name != "Unassigned", "sales-ops") + "@northwind.example"
    order = ["rule_id", "rule_name", "severity", "object", "record_id", "account_id", "account_name",
             "owner_id", "owner_name", "region", "issue_detail", "recommended_action", "owner_email"]
    return e[order].sort_values(["severity", "rule_id", "region", "owner_name", "record_id"]).reset_index(drop=True)


def quarantine_ids(exc: pd.DataFrame) -> dict[str, set]:
    """Records excluded from the reporting model because of BLOCK rules."""
    b = exc[exc.severity == "BLOCK"]
    return {
        "Opportunity": set(b[b.rule_id.isin(["R02", "R03", "R06", "R10"])].record_id),
        "OpportunityHistory": set(b[b.rule_id == "R23"].record_id),
        "Pursuit__c": set(b[b.rule_id == "R19"].record_id),
    }
