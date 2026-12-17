"""Seeded generator for synthetic Salesforce-style CRM exports.

Builds one "true" event history for every opportunity (stage changes, close-date
slips, amount changes) and then materialises weekly Data Loader-style export
drops (data/raw/YYYY-MM-DD/*.csv) from it. Realistic data-quality issues are
injected per drop with stable hashing, so an issue can appear in one week, persist,
and be fixed in a later week - just like a real CRM.

Everything is fictional: "Northwind Advisory" and all names are generated.
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from .config import (
    INDUSTRIES,
    LEAD_SOURCES,
    OPEN_STAGES,
    OPP_TYPES,
    STAGE_FORECAST,
    STAGE_PROBABILITY,
    STAGES,
)

DEFAULT_SNAPSHOTS = ["2026-11-23", "2026-11-30", "2026-12-07", "2026-12-14"]
HISTORY_START = date(2024, 10, 1)  # warm-up so 2025 reporting starts at steady state

REGION_REPS = {"NA": 14, "EMEA": 12, "APAC": 8, "LATAM": 6}
REGION_COUNTRIES = {
    "NA": [("United States", ["CA", "NY", "TX", "IL", "WA", "MA", "GA", "CO"]), ("Canada", ["ON", "BC", "QC", "AB"])],
    "EMEA": [("United Kingdom", [""]), ("Germany", [""]), ("France", [""]), ("Netherlands", [""]), ("United Arab Emirates", [""])],
    "APAC": [("Australia", ["NSW", "VIC", "QLD"]), ("Singapore", [""]), ("Japan", [""]), ("India", ["KA", "MH", "TN"])],
    "LATAM": [("Brazil", ["SP", "RJ"]), ("Mexico", ["CDMX", "NL"]), ("Chile", [""])],
}
# Opportunity-generation weight per region (EMEA generates less pipeline per rep)
REGION_OPP_WEIGHT = {"NA": 1.0, "EMEA": 0.8, "APAC": 1.05, "LATAM": 1.0}
# Per-stage advance multiplier per region (compounds across 5 stages)
REGION_WIN_FACTOR = {"NA": 1.0, "EMEA": 0.97, "APAC": 1.03, "LATAM": 0.99}
# Finance sets quota relative to historical bookings with a stretch factor
REGION_QUOTA_STRETCH = {"NA": 1.05, "EMEA": 1.30, "APAC": 0.98, "LATAM": 1.12}

BASE_ADVANCE = [0.76, 0.75, 0.73, 0.72, 0.75]
STAGE_MEAN_DAYS = [14, 20, 25, 28, 18]
PRODUCTS = [
    "Advisory Retainer",
    "Data Strategy",
    "Process Review",
    "Cloud Migration Advisory",
    "Risk Assessment",
    "Managed Analytics",
    "Pricing Study",
    "Operating Model Design",
]
FIRST = [
    "Aarav", "Maya", "Liam", "Sofia", "Noah", "Ava", "Ethan", "Isla", "Lucas", "Mila", "Omar", "Priya",
    "Mateo", "Hana", "Leo", "Zara", "Arjun", "Elena", "Kai", "Nora", "Ravi", "Chloe", "Diego", "Amara",
    "Felix", "Ines", "Jonah", "Lena", "Marco", "Yuki", "Tariq", "Freya", "Sami", "Clara", "Iker", "Anya",
    "Theo", "Leila", "Bruno", "Mei", "Oscar", "Dina", "Hugo", "Sana", "Victor",
]
LAST = [
    "Patel", "Novak", "Okafor", "Lindqvist", "Moreau", "Tanaka", "Silva", "Kowalski", "Haddad", "Reyes",
    "Fischer", "Nair", "Brennan", "Costa", "Yamamoto", "Duarte", "Hughes", "Rossi", "Kaur", "Larsen",
    "Mendes", "Petrov", "Quinn", "Sato", "Varga", "Weber", "Achebe", "Bianchi", "Castro", "Dubois",
    "Eriksen", "Ferreira", "Gallo", "Holm", "Iyer", "Jansen", "Kim", "Lopez", "Mbeki", "Nielsen",
    "Ortega", "Park", "Ramos", "Schmidt", "Torres",
]
ACC_A = [
    "Apex", "Bluewater", "Cedar", "Summit", "Harbor", "Ironwood", "Maple", "Northgate", "Silverline", "Brightpath",
    "Copperleaf", "Driftwood", "Evergreen", "Falcon", "Granite", "Highland", "Juniper", "Keystone", "Lakeshore",
    "Meridian", "Oakridge", "Pinecrest", "Quarry", "Riverbend", "Sterling", "Tidewater", "Umber", "Vantage",
    "Willow", "Zephyr",
]
ACC_B = ["Ridge", "Point", "Field", "Stone", "Bay", "Gate", "Peak", "Line", "Works", "Labs", "Crest", "Haven", "Forge", "Vale"]
ACC_C = [
    "Holdings", "Group", "Industries", "Partners", "Logistics", "Health", "Systems", "Foods", "Energy", "Capital",
    "Retail", "Insurance", "Telecom", "Manufacturing", "Learning",
]


# --------------------------------------------------------------------------- helpers
def sfid(prefix: str, n: int) -> str:
    """18-character Salesforce-looking Id (prefix + pod + base62 counter)."""
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    s = ""
    while True:
        n, r = divmod(n, 62)
        s = chars[r] + s
        if n == 0:
            break
    return prefix + "Nw000" + s.rjust(10, "0")


def stable_u(key: str, salt: str) -> float:
    h = hashlib.md5(f"{salt}:{key}".encode()).hexdigest()
    return int(h[:8], 16) / 2**32


def issue_active(key: str, salt: str, rate: float, week: int) -> bool:
    """True if a planted issue of type `salt` exists on `key` in week index `week`.

    ~70% of issues exist from the first drop, the rest appear later; ~40% get
    fixed one to three weeks after they appear.
    """
    if stable_u(key, salt) >= rate:
        return False
    u_intro = stable_u(key, salt + ":intro")
    intro = 0 if u_intro < 0.7 else 1 + int((u_intro - 0.7) / 0.3 * 3)
    u_fix = stable_u(key, salt + ":fix")
    fix = 99 if u_fix < 0.6 else intro + 1 + int((u_fix - 0.6) / 0.4 * 3)
    return intro <= week < fix


def sf_dt(ts: pd.Series) -> pd.Series:
    return ts.dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def sf_bool(s: pd.Series) -> pd.Series:
    return s.map({True: "true", False: "false"})


# --------------------------------------------------------------------------- truth model
def _build_users(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    names = [(f, l) for f, l in zip(rng.permutation(FIRST), rng.permutation(LAST))]
    k = 0

    def nm():
        nonlocal k
        f, l = names[k % len(names)]
        k += 1
        return f"{f} {l}"

    vp_id = sfid("005", 1)
    rows.append(dict(Id=vp_id, Name=nm(), Region__c="Global", Team__c="Leadership", ManagerId="", role="vp",
                     start=date(2018, 1, 1), leave=None))
    n = 2
    managers = {}
    for region in REGION_REPS:
        mid = sfid("005", n)
        n += 1
        managers[region] = mid
        rows.append(dict(Id=mid, Name=nm(), Region__c=region, Team__c="Management", ManagerId=vp_id, role="manager",
                         start=date(2019, 1, 1), leave=None))
    for region, cnt in REGION_REPS.items():
        for i in range(cnt):
            rid = sfid("005", n)
            n += 1
            team = "Enterprise" if i % 3 == 0 else "Commercial"
            start = date(2020, 1, 1) + timedelta(days=int(rng.integers(0, 1500)))
            start = min(start, date(2024, 6, 1))
            leave = None
            if region == "EMEA" and i == cnt - 1:
                start = date(2026, 6, 1)  # new hire
            if region == "NA" and i == 3:
                leave = date(2026, 9, 30)
            if region == "APAC" and i == 2:
                leave = date(2026, 11, 25)  # leaves between drop 1 and drop 2
            rows.append(dict(Id=rid, Name=nm(), Region__c=region, Team__c=team, ManagerId=managers[region], role="rep",
                             start=start, leave=leave))
    users = pd.DataFrame(rows)
    users["skill"] = np.where(users.role == "rep", np.clip(rng.lognormal(0, 0.06, len(users)), 0.88, 1.12), 1.0)
    users["Email"] = users.Name.str.lower().str.replace(" ", ".", regex=False) + "@northwind.example"
    return users


def _build_accounts(rng: np.random.Generator, users: pd.DataFrame, n_accounts: int) -> pd.DataFrame:
    combos = [f"{a} {b} {c}" for a in ACC_A for b in ACC_B for c in ACC_C]
    names = rng.choice(combos, size=n_accounts, replace=False)
    reps = users[users.role == "rep"]
    region_w = np.array([REGION_REPS[r] for r in REGION_REPS], dtype=float)
    regions = rng.choice(list(REGION_REPS), size=n_accounts, p=region_w / region_w.sum())
    rows = []
    for i in range(n_accounts):
        region = regions[i]
        country, states = REGION_COUNTRIES[region][int(rng.integers(0, len(REGION_COUNTRIES[region])))]
        rr = reps[(reps.Region__c == region) & (reps.start < date(2026, 1, 1))]
        owner = rr.Id.iloc[int(rng.integers(0, len(rr)))]
        rows.append(dict(
            Id=sfid("001", i + 1),
            Name=names[i],
            Industry=INDUSTRIES[int(rng.integers(0, len(INDUSTRIES)))],
            BillingCountry=country,
            BillingState=states[int(rng.integers(0, len(states)))],
            AnnualRevenue=float(round(rng.lognormal(np.log(250e6), 1.1), -5)),
            OwnerId=owner,
            region=region,
        ))
    acc = pd.DataFrame(rows)
    # new hire takes over ~20 EMEA accounts
    new_hire = users[(users.Region__c == "EMEA") & (users.start == date(2026, 6, 1))].Id.iloc[0]
    emea_idx = acc.index[acc.region == "EMEA"]
    take = rng.choice(emea_idx, size=min(20, len(emea_idx)), replace=False)
    acc["prev_owner"] = acc.OwnerId
    acc.loc[take, "OwnerId"] = new_hire
    rev_rank = acc.AnnualRevenue.rank(pct=True)
    acc["size_factor"] = 0.6 + rev_rank.to_numpy()
    acc["weight"] = rng.lognormal(0, 0.8, len(acc)) * acc.region.map(REGION_OPP_WEIGHT)
    acc["IsActive__c"] = rng.random(len(acc)) > 0.03
    return acc


def _simulate(rng: np.random.Generator, users: pd.DataFrame, acc: pd.DataFrame, n_opps: int, end: date):
    days = (end - HISTORY_START).days
    t = np.arange(days)
    month = np.array([(HISTORY_START + timedelta(days=int(d))).month for d in t])
    season = 1 + 0.15 * np.isin(month, [3, 6, 9, 10]) - 0.2 * np.isin(month, [12, 8])
    w = (1 + 0.35 * t / days) * season
    created_off = np.sort(rng.choice(t, size=n_opps, p=w / w.sum()))
    acc_idx = rng.choice(len(acc), size=n_opps, p=(acc.weight / acc.weight.sum()).to_numpy())
    users_by_id = users.set_index("Id")
    reps = users[users.role == "rep"]

    opps, events = [], []
    for i in range(n_opps):
        a = acc.iloc[acc_idx[i]]
        created = HISTORY_START + timedelta(days=int(created_off[i]))
        owner = a.OwnerId
        u = users_by_id.loc[owner]
        if created < u.start:
            owner = a.prev_owner
            u = users_by_id.loc[owner]
        if u.leave is not None and created >= u.leave:
            pool = reps[(reps.Region__c == a.region) & (reps.leave.isna()) & (reps.Id != owner)]
            owner = pool.Id.iloc[int(stable_u(a.Id, "realloc") * len(pool))]
            u = users_by_id.loc[owner]
        oid = sfid("006", i + 1)
        otype = OPP_TYPES[int(rng.choice(3, p=[0.55, 0.3, 0.15]))]
        tfac = {"New Customer": 1.0, "Existing Customer - Upgrade": 0.6, "Existing Customer - Replacement": 0.8}[otype]
        amount = float(round(rng.lognormal(np.log(42000), 0.65) * tfac * a.size_factor, -2))
        lead = LEAD_SOURCES[int(rng.choice(len(LEAD_SOURCES), p=[0.24, 0.12, 0.16, 0.1, 0.1, 0.1, 0.08, 0.1]))]
        lead_f = {"Partner Referral": 1.03, "Employee Referral": 1.03, "Purchased List": 0.95}.get(lead, 1.0)
        opps.append(dict(Id=oid, AccountId=a.Id, Name=f"{a.Name} - {PRODUCTS[int(rng.integers(0, len(PRODUCTS)))]}",
                         OwnerId=owner, created=created, LeadSource=lead, Type=otype, region=a.region))

        ts = datetime.combine(created, datetime.min.time()) + timedelta(hours=int(rng.integers(8, 18)),
                                                                            minutes=int(rng.integers(0, 60)))
        close = created + timedelta(days=int(rng.gamma(4, 20)) + 20)
        stage = 0
        events.append((oid, ts, STAGES[0], amount, STAGE_PROBABILITY[STAGES[0]], close))
        p_adv = [min(0.95, b * REGION_WIN_FACTOR[a.region] * u.skill * lead_f) for b in BASE_ADVANCE]
        while True:
            dur = max(1.0, rng.gamma(2.0, STAGE_MEAN_DAYS[stage] / 2.0))
            win_step = rng.random() < p_adv[stage]
            if not win_step:
                dur *= 1.3
            tn = ts + timedelta(days=dur, hours=float(rng.uniform(-3, 3)))
            # close-date slips while the deal is still in progress
            if close < tn.date():
                slip_ts = max(ts + timedelta(hours=2),
                              datetime.combine(close, datetime.min.time()) - timedelta(days=int(rng.integers(0, 5)))
                              + timedelta(hours=10))
                close = tn.date() + timedelta(days=int(rng.integers(7, 40)))
                events.append((oid, slip_ts, STAGES[stage], amount, STAGE_PROBABILITY[STAGES[stage]], close))
            if win_step and stage == 4:
                events.append((oid, tn, "Closed Won", amount, 100, tn.date()))
                break
            if not win_step:
                events.append((oid, tn, "Closed Lost", amount, 0, tn.date()))
                break
            stage += 1
            if rng.random() < 0.25:
                amount = float(round(amount * rng.uniform(0.8, 1.2), -2))
            events.append((oid, tn, STAGES[stage], amount, STAGE_PROBABILITY[STAGES[stage]], close))
            ts = tn
    opp = pd.DataFrame(opps)
    ev = pd.DataFrame(events, columns=["OpportunityId", "ts", "StageName", "Amount", "Probability", "CloseDate"])
    ev = ev.sort_values(["OpportunityId", "ts"], kind="stable").reset_index(drop=True)
    return opp, ev


def _build_quota(rng, users, opp, ev, months, end: date) -> pd.DataFrame:
    won = ev[(ev.StageName == "Closed Won") & (ev.ts < datetime.combine(end, datetime.min.time()))].merge(opp[["Id", "region"]], left_on="OpportunityId", right_on="Id")
    won["month"] = pd.to_datetime(won.CloseDate).dt.to_period("M")
    reps = users[users.role == "rep"]
    rows = []
    for region in REGION_REPS:
        rw = won[won.region == region]
        # mean monthly bookings over the 2nd half of the window, as Finance would baseline
        win_months = [m for m in months[len(months) // 2:] if m.to_timestamp().date() < end.replace(day=1)]
        recent = rw[rw.month.isin(win_months)]
        base = recent.Amount.sum() / max(1, len(win_months))
        for i, m in enumerate(months):
            mstart = m.to_timestamp().date()
            growth = 0.9 + 0.2 * i / len(months)
            active = reps[(reps.Region__c == region) & (reps.start <= mstart)
                          & (reps.leave.isna() | (reps.leave > mstart))]
            if len(active) == 0:
                continue
            per = base * growth * REGION_QUOTA_STRETCH[region] / len(active)
            for _, r in active.iterrows():
                f = 0.85 + 0.3 * stable_u(r.Id, "quota")
                if r.start > mstart - timedelta(days=90):
                    f *= 0.5  # ramping new hire
                rows.append(dict(OwnerId=r.Id, Month=mstart.isoformat(), Quota_Amount=float(round(per * f, -3))))
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- snapshot export
def _materialise(snap: date, week: int, users, acc, opp, ev, quota, seed: int) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed * 100 + week)
    cutoff = datetime.combine(snap, datetime.min.time())
    s_ts = pd.Timestamp(cutoff)

    # ---- User
    u = users.copy()
    u["IsActive"] = u.leave.apply(lambda d: not (d is not None and d <= snap)) & (u.start <= snap)
    user_out = u[["Id", "Name", "Region__c", "Team__c", "IsActive", "ManagerId"]].copy()
    user_out["IsActive"] = sf_bool(user_out.IsActive)

    # ---- Opportunity (state as of cutoff)
    o = opp[pd.to_datetime(opp.created) < s_ts].copy()
    e = ev[ev.ts < cutoff]
    last = e.groupby("OpportunityId").tail(1).set_index("OpportunityId")
    o = o.join(last, on="Id")
    o["CreatedDate"] = e.groupby("OpportunityId").ts.first().reindex(o.Id).to_numpy()
    o["IsClosed"] = o.StageName.isin(["Closed Won", "Closed Lost"])
    o["IsWon"] = o.StageName == "Closed Won"
    o["ForecastCategoryName"] = o.StageName.map(STAGE_FORECAST)
    last_ev_date = pd.to_datetime(o.ts).dt.normalize()
    gap = (s_ts - pd.Timedelta(days=1) - last_ev_date).dt.days.clip(lower=0)
    act_back = np.minimum(np.floor(rng.exponential(6, len(o))), gap.to_numpy())
    o["LastActivityDate"] = np.where(o.IsClosed, last_ev_date,
                                     s_ts - pd.Timedelta(days=1) - pd.to_timedelta(act_back, unit="D"))
    o["LastActivityDate"] = pd.to_datetime(o.LastActivityDate)
    o["LastModifiedDate"] = np.maximum(pd.to_datetime(o.ts), o.LastActivityDate + pd.Timedelta(hours=16))
    o["CloseDate"] = pd.to_datetime(o.CloseDate)

    # week-4 fix: half of the departed NA rep's open deals get reassigned
    leaver_na = users[(users.Region__c == "NA") & users.leave.notna()].Id.tolist()
    reps_na = users[(users.Region__c == "NA") & (users.role == "rep") & users.leave.isna()].Id.tolist()
    if week >= 3:
        m = o.OwnerId.isin(leaver_na) & ~o.IsClosed
        for idx in o.index[m]:
            if stable_u(o.at[idx, "Id"], "reassign") < 0.5:
                o.at[idx, "OwnerId"] = reps_na[int(stable_u(o.at[idx, "Id"], "to") * len(reps_na))]

    # ---- planted opportunity issues
    ids = o.Id.tolist()
    is_open = (~o.IsClosed).to_numpy()

    def pick(salt, rate, open_only=False):
        mask = np.array([issue_active(i, salt, rate, week) for i in ids])
        return mask & is_open if open_only else mask

    m = pick("noowner", 0.008); o.loc[m, "OwnerId"] = ""
    m = pick("prob", 0.02)
    o.loc[m, "Probability"] = o.loc[m, "Probability"].map(lambda p: 70 if p < 50 else 30)
    m = pick("flags", 0.005); o.loc[m, "IsWon"] = ~o.loc[m, "IsWon"]
    m = pick("forecast", 0.01)
    o.loc[m, "ForecastCategoryName"] = o.loc[m, "ForecastCategoryName"].map(
        lambda f: "Commit" if f != "Commit" else "Pipeline")
    m = pick("amount", 0.012)
    sub = o.index[m]
    for idx in sub:
        k_u = stable_u(o.at[idx, "Id"], "amtkind")
        o.at[idx, "Amount"] = np.nan if k_u < 0.5 else (0.0 if k_u < 0.8 else -abs(o.at[idx, "Amount"]))
    m = pick("outlier", 0.002); o.loc[m, "Amount"] = o.loc[m, "Amount"] * 100
    m = pick("pastclose", 0.06, open_only=True)
    for idx in o.index[m]:
        back = 3 + int(stable_u(o.at[idx, "Id"], "pcb") * 57)
        nd = s_ts - pd.Timedelta(days=back)
        if nd > o.at[idx, "CreatedDate"]:
            o.at[idx, "CloseDate"] = nd.normalize()
    m = pick("closebeforecreate", 0.003)
    o.loc[m, "CloseDate"] = (pd.to_datetime(o.loc[m, "CreatedDate"]).dt.normalize()
                             - pd.Timedelta(days=12))
    m = pick("stale", 0.15, open_only=True)
    for idx in o.index[m]:
        back = 61 + int(stable_u(o.at[idx, "Id"], "stb") * 90)
        nd = s_ts - pd.Timedelta(days=back)
        if nd > o.at[idx, "CreatedDate"]:
            o.at[idx, "LastActivityDate"] = nd.normalize()
    m = pick("leadsource", 0.01); o.loc[m, "LeadSource"] = ""
    m = pick("stagefmt", 0.01)
    o.loc[m, "StageName"] = o.loc[m, "StageName"].map(lambda s: f" {s.lower()} " if len(s) % 2 else s.upper())
    m = pick("badstage", 0.002)
    o.loc[m, "StageName"] = ["Discovery" if stable_u(i, "bs") < 0.5 else "Verbal Commit" for i in o.loc[m, "Id"]]
    m = pick("orphan", 0.003)
    o.loc[m, "AccountId"] = [sfid("001", 900000 + int(stable_u(i, "orph") * 9999)) for i in o.loc[m, "Id"]]
    m = pick("req", 0.002)
    o["CloseDate"] = o.CloseDate.astype(object)
    o.loc[m, "CloseDate"] = None
    dup = pick("dup", 0.002)
    dups = o[dup].copy()
    dups["LastModifiedDate"] = pd.to_datetime(dups.LastModifiedDate) - pd.Timedelta(days=2)
    o = pd.concat([o, dups], ignore_index=True)

    opp_out = pd.DataFrame({
        "Id": o.Id,
        "AccountId": o.AccountId,
        "Name": o.Name,
        "StageName": o.StageName,
        "Amount": o.Amount,
        "Probability": o.Probability.astype("Int64"),
        "CloseDate": pd.to_datetime(o.CloseDate).dt.strftime("%Y-%m-%d"),
        "CreatedDate": sf_dt(pd.to_datetime(o.CreatedDate)),
        "LastModifiedDate": sf_dt(pd.to_datetime(o.LastModifiedDate)),
        "LastActivityDate": pd.to_datetime(o.LastActivityDate).dt.strftime("%Y-%m-%d"),
        "LeadSource": o.LeadSource,
        "Type": o.Type,
        "ForecastCategoryName": o.ForecastCategoryName,
        "OwnerId": o.OwnerId,
        "IsClosed": sf_bool(o.IsClosed),
        "IsWon": sf_bool(o.IsWon),
    })

    # ---- Account
    a = acc.copy()
    first_opp = opp.groupby("AccountId").created.min()
    acc_created = []
    for _, r in a.iterrows():
        base = date(2019, 1, 1) + timedelta(days=int(stable_u(r.Id, "acd") * 2400))
        fo = first_opp.get(r.Id)
        if fo is not None and base >= fo:
            base = fo - timedelta(days=30)
        acc_created.append(datetime.combine(base, datetime.min.time()) + timedelta(hours=9))
    a["CreatedDate"] = pd.to_datetime(pd.Series(acc_created, index=a.index))
    names = a.Name.tolist()
    for idx in a.index:
        aid = a.at[idx, "Id"]
        if issue_active(aid, "dupname", 0.02, week):
            src = names[int(stable_u(aid, "dupsrc") * len(names))]
            a.at[idx, "Name"] = src.upper() if stable_u(aid, "dupcase") < 0.3 else src
        if issue_active(aid, "noindustry", 0.01, week):
            a.at[idx, "Industry"] = ""
    acc_out = pd.DataFrame({
        "Id": a.Id, "Name": a.Name, "Industry": a.Industry, "BillingCountry": a.BillingCountry,
        "BillingState": a.BillingState, "AnnualRevenue": a.AnnualRevenue, "OwnerId": a.OwnerId,
        "IsActive__c": sf_bool(a.IsActive__c), "CreatedDate": sf_dt(a.CreatedDate),
    })

    # ---- OpportunityHistory
    h = e.copy()
    h["CreatedDate"] = h.ts
    hist_ids = h.OpportunityId.unique()
    swap = [oid for oid in hist_ids if issue_active(oid, "historder", 0.01, week)]
    for oid in swap:
        rows = h.index[(h.OpportunityId == oid)]
        stage_rows = [r for k, r in enumerate(rows) if k == 0 or h.at[r, "StageName"] != h.at[rows[k - 1], "StageName"]]
        if len(stage_rows) >= 3:
            r1, r2 = stage_rows[1], stage_rows[2]
            h.loc[r1, "CreatedDate"], h.loc[r2, "CreatedDate"] = h.at[r2, "CreatedDate"], h.at[r1, "CreatedDate"]
    n_orph = max(1, int(len(h) * 0.001))
    orph = h.sample(n=n_orph, random_state=seed + week).copy()
    orph["OpportunityId"] = [sfid("006", 800000 + k) for k in range(n_orph)]
    h = pd.concat([h, orph], ignore_index=True)
    hist_out = pd.DataFrame({
        "OpportunityId": h.OpportunityId, "StageName": h.StageName, "Amount": h.Amount,
        "Probability": h.Probability.astype(int), "CloseDate": pd.to_datetime(h.CloseDate).dt.strftime("%Y-%m-%d"),
        "CreatedDate": sf_dt(pd.to_datetime(h.CreatedDate)),
    })

    # ---- Pursuit__c
    pur_rows = []
    state = o.drop_duplicates("Id").set_index("Id")
    opp_ord = {oid: n + 1 for n, oid in enumerate(opp.Id)}
    threshold = float(ev.groupby("OpportunityId").Amount.first().quantile(0.78))
    na = e[e.StageName == "Needs Analysis"].groupby("OpportunityId").ts.first()
    prop = e[e.StageName == "Proposal/Price Quote"].groupby("OpportunityId").ts.first()
    first_amt = ev.groupby("OpportunityId").Amount.first()
    k = 0
    for oid, na_ts in na.items():
        if first_amt[oid] < threshold or oid not in state.index:
            continue
        k += 1
        pid = sfid("a0P", opp_ord[oid])
        u_dec = stable_u(oid, "bid")
        decided = na_ts + timedelta(days=5) < cutoff
        decision = "Pending" if not decided else ("No Bid" if u_dec < 0.1 else "Bid")
        due = (na_ts + timedelta(days=14 + int(stable_u(oid, "due") * 16))).date()
        sub_ts = prop.get(oid)
        submitted = sub_ts.date() if (decision == "Bid" and sub_ts is not None and sub_ts < cutoff) else None
        stg = state.at[oid, "StageName"]
        stg = stg.strip().title() if isinstance(stg, str) else stg
        if decision == "Pending":
            status = "Not Started"
        elif decision == "No Bid":
            status = "No Bid"
        elif "Won" in str(stg):
            status = "Won"
        elif "Lost" in str(stg):
            status = "Lost"
            if issue_active(oid, "purstale", 0.08, week):
                status = "Submitted" if submitted else "In Progress"
        else:
            status = "Submitted" if submitted else "In Progress"
        if status in ("Submitted", "Won") and submitted and issue_active(oid, "pursubdate", 0.02, week):
            submitted = None
        lead_pool = users[(users.Region__c == state.at[oid, "region"]) & (users.role != "vp")].Id.tolist()
        lead = lead_pool[int(stable_u(oid, "plead") * len(lead_pool))]
        target = oid
        if issue_active(oid, "purorphan", 0.005, week):
            target = sfid("006", 700000 + k)
        pur_rows.append(dict(Id=pid, Opportunity__c=target, Pursuit_Lead__c=lead, Status__c=status,
                             Bid_Decision__c=decision, Proposal_Due_Date__c=due.isoformat(),
                             Submitted_Date__c=submitted.isoformat() if submitted else ""))
    pur_out = pd.DataFrame(pur_rows)

    # ---- Quota (Finance file) with planted issues
    q = quota.copy()
    latam = users[(users.Region__c == "LATAM") & (users.role == "rep")].Id.iloc[0]
    q = q[~((q.OwnerId == latam) & (q.Month == "2026-10-01"))]  # missing quota row
    if week < 3:  # unknown owner rows, removed by Finance in the 4th drop
        extra = pd.DataFrame([dict(OwnerId=sfid("005", 990), Month=m, Quota_Amount=150000.0)
                              for m in ["2026-10-01", "2026-11-01", "2026-12-01"]])
        q = pd.concat([q, extra], ignore_index=True)

    return {"Account": acc_out, "User": user_out, "Opportunity": opp_out, "OpportunityHistory": hist_out,
            "Pursuit__c": pur_out, "Quota": q}


def generate(raw_dir: Path, seed: int = 42, n_accounts: int = 1500, n_opps: int = 10000,
             snapshots: list[str] | None = None) -> dict:
    snapshots = snapshots or DEFAULT_SNAPSHOTS
    rng = np.random.default_rng(seed)
    end = date.fromisoformat(snapshots[-1])
    users = _build_users(rng)
    acc = _build_accounts(rng, users, n_accounts)
    opp, ev = _simulate(rng, users, acc, n_opps, end)
    months = list(pd.period_range("2025-01", "2027-03", freq="M"))
    quota = _build_quota(rng, users, opp, ev, months, end)
    summary = {}
    raw_dir = Path(raw_dir)
    for week, s in enumerate(snapshots):
        files = _materialise(date.fromisoformat(s), week, users, acc, opp, ev, quota, seed)
        d = raw_dir / s
        d.mkdir(parents=True, exist_ok=True)
        for name, df in files.items():
            df.to_csv(d / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")
        summary[s] = {k: len(v) for k, v in files.items()}
    return summary
