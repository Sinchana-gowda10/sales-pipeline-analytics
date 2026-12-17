"""Ingest one weekly export drop and standardise types/values."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .config import STAGES

OBJECTS = ["Account", "User", "Opportunity", "OpportunityHistory", "Pursuit__c", "Quota"]
_STAGE_LOOKUP = {s.lower(): s for s in STAGES}


def read_drop(folder: Path) -> dict[str, pd.DataFrame]:
    """Read every CSV as text. keep_default_na=False stops pandas turning the
    region code 'NA' into a missing value; only empty strings become null."""
    out = {}
    for name in OBJECTS:
        f = Path(folder) / f"{name}.csv"
        if not f.exists():
            raise FileNotFoundError(f"Export file missing from drop: {f}")
        out[name] = pd.read_csv(f, dtype=str, keep_default_na=False, na_values=[""], encoding="utf-8")
    return out


def _dt(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, utc=True, errors="coerce").dt.tz_localize(None).astype("datetime64[us]")


def _d(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, errors="coerce", format="%Y-%m-%d").astype("datetime64[us]")


def _b(s: pd.Series) -> pd.Series:
    return s.str.strip().str.lower().map({"true": True, "false": False, "1": True, "0": False}).astype("boolean")


def _strip(df: pd.DataFrame) -> pd.DataFrame:
    for c in df.columns:
        if df[c].dtype == object or str(df[c].dtype) in ("str", "string"):
            df[c] = df[c].str.strip()
            df.loc[df[c] == "", c] = None
    return df


def standardise(raw: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], dict[str, int]]:
    """Type-cast and clean. Returns cleaned tables and counts of values fixed."""
    log: dict[str, int] = {}
    t = {k: _strip(v.copy()) for k, v in raw.items()}

    a = t["Account"]
    a["AnnualRevenue"] = pd.to_numeric(a.AnnualRevenue, errors="coerce")
    a["IsActive__c"] = _b(a.IsActive__c)
    a["CreatedDate"] = _dt(a.CreatedDate)

    u = t["User"]
    u["IsActive"] = _b(u.IsActive)

    o = t["Opportunity"]
    original = o.StageName.copy()
    mapped = o.StageName.str.lower().map(_STAGE_LOOKUP)
    o["StageName"] = mapped.where(mapped.notna(), o.StageName)
    log["stage_values_standardised"] = int(((original != o.StageName) & original.notna()).sum())
    o["Amount"] = pd.to_numeric(o.Amount, errors="coerce")
    o["Probability"] = pd.to_numeric(o.Probability, errors="coerce")
    for c in ["CloseDate", "LastActivityDate"]:
        o[c] = _d(o[c])
    for c in ["CreatedDate", "LastModifiedDate"]:
        o[c] = _dt(o[c])
    o["IsClosed"] = _b(o.IsClosed)
    o["IsWon"] = _b(o.IsWon)

    h = t["OpportunityHistory"]
    h["Amount"] = pd.to_numeric(h.Amount, errors="coerce")
    h["Probability"] = pd.to_numeric(h.Probability, errors="coerce")
    h["CloseDate"] = _d(h.CloseDate)
    h["CreatedDate"] = _dt(h.CreatedDate)

    p = t["Pursuit__c"]
    for c in ["Proposal_Due_Date__c", "Submitted_Date__c"]:
        p[c] = _d(p[c])

    q = t["Quota"]
    q["Month"] = _d(q.Month)
    q["Quota_Amount"] = pd.to_numeric(q.Quota_Amount, errors="coerce")

    log["blank_strings_to_null"] = int(sum(v.isna().sum().sum() for v in t.values())
                                       - sum(v.isna().sum().sum() for v in raw.values()))
    return t, log


def load_snapshot(raw_root: Path, snapshot: str) -> tuple[dict[str, pd.DataFrame], dict[str, pd.DataFrame], dict]:
    raw = read_drop(Path(raw_root) / snapshot)
    clean, log = standardise(raw)
    return raw, clean, log
