from __future__ import annotations

import pandas as pd
import pytest

from pipeline.config import Paths
from pipeline.generate import generate

SNAP = "2026-12-14"


def _ts(s):
    return pd.Timestamp(s)


def make_clean_tables() -> dict[str, pd.DataFrame]:
    """A tiny, hand-built dataset that passes every validation rule."""
    users = pd.DataFrame({
        "Id": ["U1", "U2", "M1"], "Name": ["Rep One", "Rep Two", "Manager One"],
        "Region__c": ["NA", "EMEA", "NA"], "Team__c": ["Enterprise", "Commercial", "Management"],
        "IsActive": pd.array([True, True, True], dtype="boolean"), "ManagerId": ["M1", "M1", None],
    })
    account = pd.DataFrame({
        "Id": ["A1", "A2", "A3"], "Name": ["Alpha Works", "Beta Labs", "Gamma Group"],
        "Industry": ["Banking", "Retail", "Energy"], "BillingCountry": ["United States", "Germany", "Canada"],
        "BillingState": ["NY", None, "ON"], "AnnualRevenue": [1e8, 2e8, 3e8], "OwnerId": ["U1", "U2", "U1"],
        "IsActive__c": pd.array([True, True, True], dtype="boolean"),
        "CreatedDate": [_ts("2020-01-01")] * 3,
    })
    snap = _ts(SNAP)
    opp = pd.DataFrame({
        "Id": ["O1", "O2", "O3", "O4", "O5"],
        "AccountId": ["A1", "A1", "A2", "A2", "A3"],
        "Name": ["Alpha - Data Strategy", "Alpha - Review", "Beta - Retainer", "Beta - Pricing", "Gamma - Risk"],
        "StageName": ["Prospecting", "Closed Won", "Closed Lost", "Negotiation/Review", "Needs Analysis"],
        "Amount": [50000.0, 40000.0, 30000.0, 60000.0, 45000.0],
        "Probability": [10, 100, 0, 80, 40],
        "CloseDate": [snap + pd.Timedelta(days=30), snap - pd.Timedelta(days=10), snap - pd.Timedelta(days=5),
                      snap + pd.Timedelta(days=20), snap + pd.Timedelta(days=45)],
        "CreatedDate": [snap - pd.Timedelta(days=20), snap - pd.Timedelta(days=100), snap - pd.Timedelta(days=60),
                        snap - pd.Timedelta(days=80), snap - pd.Timedelta(days=40)],
        "LastModifiedDate": [snap - pd.Timedelta(days=2)] * 5,
        "LastActivityDate": [snap - pd.Timedelta(days=3), snap - pd.Timedelta(days=10), snap - pd.Timedelta(days=5),
                             snap - pd.Timedelta(days=4), snap - pd.Timedelta(days=6)],
        "LeadSource": ["Web", "Partner Referral", "Trade Show", "Web", "Other"],
        "Type": ["New Customer"] * 5,
        "ForecastCategoryName": ["Pipeline", "Closed", "Omitted", "Commit", "Best Case"],
        "OwnerId": ["U1", "U1", "U2", "U2", "U1"],
        "IsClosed": pd.array([False, True, True, False, False], dtype="boolean"),
        "IsWon": pd.array([False, True, False, False, False], dtype="boolean"),
    })
    hist_rows = []
    paths = {
        "O1": ["Prospecting"],
        "O2": ["Prospecting", "Qualification", "Needs Analysis", "Proposal/Price Quote", "Negotiation/Review", "Closed Won"],
        "O3": ["Prospecting", "Qualification", "Closed Lost"],
        "O4": ["Prospecting", "Qualification", "Needs Analysis", "Proposal/Price Quote", "Negotiation/Review"],
        "O5": ["Prospecting", "Qualification", "Needs Analysis"],
    }
    prob = {"Prospecting": 10, "Qualification": 20, "Needs Analysis": 40, "Proposal/Price Quote": 60,
            "Negotiation/Review": 80, "Closed Won": 100, "Closed Lost": 0}
    for _, o in opp.iterrows():
        for i, st in enumerate(paths[o.Id]):
            hist_rows.append(dict(OpportunityId=o.Id, StageName=st, Amount=o.Amount, Probability=prob[st],
                                  CloseDate=o.CloseDate, CreatedDate=o.CreatedDate + pd.Timedelta(days=3 * i)))
    hist = pd.DataFrame(hist_rows)
    pursuit = pd.DataFrame({
        "Id": ["P1", "P2"], "Opportunity__c": ["O4", "O2"], "Pursuit_Lead__c": ["U2", "U1"],
        "Status__c": ["In Progress", "Won"], "Bid_Decision__c": ["Bid", "Bid"],
        "Proposal_Due_Date__c": [snap + pd.Timedelta(days=10), snap - pd.Timedelta(days=40)],
        "Submitted_Date__c": [pd.NaT, snap - pd.Timedelta(days=42)],
    })
    quota = pd.DataFrame({
        "OwnerId": ["U1", "U2", "U1", "U2"],
        "Month": [_ts("2026-12-01"), _ts("2026-12-01"), _ts("2027-01-01"), _ts("2027-01-01")],
        "Quota_Amount": [100000.0, 90000.0, 100000.0, 90000.0],
    })
    return {"Account": account, "User": users, "Opportunity": opp, "OpportunityHistory": hist,
            "Pursuit__c": pursuit, "Quota": quota}


@pytest.fixture
def clean_tables():
    return make_clean_tables()


@pytest.fixture(scope="session")
def small_paths(tmp_path_factory):
    """Small generated dataset (same generator, fewer records) for end-to-end tests."""
    root = tmp_path_factory.mktemp("e2e")
    paths = Paths(root=root, raw=root / "raw", out=root / "out", tableau=root / "tableau", site=root / "site")
    generate(paths.raw, seed=7, n_accounts=200, n_opps=1200,
             snapshots=["2026-11-23", "2026-11-30", "2026-12-07", "2026-12-14"])
    return paths
