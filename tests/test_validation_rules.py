"""Every validation rule: passes on clean data and catches its planted issue."""
from __future__ import annotations

import pandas as pd
import pytest

from pipeline.validate import load_rules, quarantine_ids, run_rules
from tests.conftest import SNAP

SNAP_TS = pd.Timestamp(SNAP)


def _set(t, obj, rid, col, val, key="Id"):
    df = t[obj]
    df.loc[df[key] == rid, col] = val


def m_r01(t):
    t["Opportunity"] = pd.concat([t["Opportunity"], t["Opportunity"].iloc[[0]]], ignore_index=True)
    return "O1"


def m_r02(t):
    _set(t, "Opportunity", "O1", "CloseDate", pd.NaT)
    return "O1"


def m_r03(t):
    _set(t, "Opportunity", "O1", "AccountId", "A_MISSING")
    return "O1"


def m_r04(t):
    _set(t, "Opportunity", "O1", "OwnerId", None)
    return "O1"


def m_r05(t):
    _set(t, "Opportunity", "O4", "OwnerId", "U_GONE")
    return "O4"


def m_r06(t):
    _set(t, "Opportunity", "O1", "StageName", "Discovery")
    return "O1"


def m_r07(t):
    _set(t, "Opportunity", "O1", "Probability", 70)
    return "O1"


def m_r08(t):
    _set(t, "Opportunity", "O3", "IsWon", True)
    return "O3"


def m_r09(t):
    _set(t, "Opportunity", "O1", "ForecastCategoryName", "Commit")
    return "O1"


def m_r10(t):
    _set(t, "Opportunity", "O1", "Amount", 0.0)
    return "O1"


def m_r11(t):
    _set(t, "Opportunity", "O1", "Amount", 5_000_000.0)
    return "O1"


def m_r12(t):
    _set(t, "Opportunity", "O1", "CloseDate", SNAP_TS - pd.Timedelta(days=5))
    return "O1"


def m_r13(t):
    _set(t, "Opportunity", "O2", "CloseDate", SNAP_TS - pd.Timedelta(days=200))
    return "O2"


def m_r14(t):
    _set(t, "Opportunity", "O4", "LastActivityDate", SNAP_TS - pd.Timedelta(days=75))
    return "O4"


def m_r15(t):
    _set(t, "Account", "A2", "IsActive__c", False)
    return "O4"


def m_r16(t):
    _set(t, "Account", "A3", "Name", " ALPHA works ")
    return "A1"


def m_r17(t):
    _set(t, "Account", "A2", "Industry", None)
    return "A2"


def m_r18(t):
    _set(t, "Account", "A3", "OwnerId", "U_GONE")
    return "A3"


def m_r19(t):
    _set(t, "Pursuit__c", "P1", "Opportunity__c", "O_MISSING")
    return "P1"


def m_r20(t):
    _set(t, "Pursuit__c", "P1", "Opportunity__c", "O3")
    return "P1"


def m_r21(t):
    _set(t, "Pursuit__c", "P2", "Submitted_Date__c", pd.NaT)
    return "P2"


def m_r22(t):
    h = t["OpportunityHistory"]
    idx = h.index[h.OpportunityId == "O4"]
    a, b = idx[1], idx[3]
    h.loc[a, "CreatedDate"], h.loc[b, "CreatedDate"] = h.at[b, "CreatedDate"], h.at[a, "CreatedDate"]
    return "O4"


def m_r23(t):
    extra = t["OpportunityHistory"].iloc[[0]].copy()
    extra["OpportunityId"] = "O_GHOST"
    t["OpportunityHistory"] = pd.concat([t["OpportunityHistory"], extra], ignore_index=True)
    return "O_GHOST"


def m_r24(t):
    extra = pd.DataFrame({"OwnerId": ["U_UNKNOWN"], "Month": [pd.Timestamp("2026-12-01")], "Quota_Amount": [5.0]})
    t["Quota"] = pd.concat([t["Quota"], extra], ignore_index=True)
    return "U_UNKNOWN|2026-12"


def m_r25(t):
    _set(t, "Opportunity", "O5", "LeadSource", None)
    return "O5"


MUTATIONS = {f"R{i:02d}": globals()[f"m_r{i:02d}"] for i in range(1, 26)}


def test_rule_catalogue_complete():
    rules = load_rules()
    assert 18 <= len(rules) <= 25
    assert {r.rule_id for r in rules} == set(MUTATIONS)
    assert {r.severity for r in rules} <= {"BLOCK", "WARN"}
    for r in rules:
        assert r.description and r.action and "SELECT" in r.sql.upper()


def test_clean_data_passes_every_rule(clean_tables):
    exc, summary = run_rules(clean_tables, SNAP)
    assert len(exc) == 0, exc[["rule_id", "record_id", "issue_detail"]].to_string()
    assert (summary.status == "PASS").all()


@pytest.mark.parametrize("rule_id", sorted(MUTATIONS))
def test_rule_catches_planted_issue(clean_tables, rule_id):
    expected = MUTATIONS[rule_id](clean_tables)
    exc, summary = run_rules(clean_tables, SNAP)
    hits = exc[exc.rule_id == rule_id]
    assert expected in set(hits.record_id), f"{rule_id} did not flag {expected}: {hits.to_dict('records')}"
    row = summary.set_index("rule_id").loc[rule_id]
    assert row.status in ("WARN", "FAIL")


def test_block_rules_drive_quarantine(clean_tables):
    m_r10(clean_tables)
    m_r19(clean_tables)
    exc, _ = run_rules(clean_tables, SNAP)
    q = quarantine_ids(exc)
    assert "O1" in q["Opportunity"]
    assert "P1" in q["Pursuit__c"]
