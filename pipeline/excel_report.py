"""Excel report builder.

Always builds the workbook with openpyxl (Tables, SUMIFS/COUNTIFS pivot-style grids,
XLOOKUP owner lookup, data validation, conditional formatting). If Microsoft Excel is
installed on Windows, excel_com.upgrade() then adds a live Power Query query, real
PivotTables and slicers on top of the same file.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

from .config import COMPANY, COVERAGE_TARGET, OPEN_STAGES, REGIONS

NAVY = "1F3A5F"
HEAD_FILL = PatternFill("solid", fgColor=NAVY)
HEAD_FONT = Font(color="FFFFFF", bold=True)
TITLE_FONT = Font(size=16, bold=True, color=NAVY)
SUB_FONT = Font(size=11, italic=True, color="666666")
MONEY = '"$"#,##0'
PCT = "0.0%"
THIN = Border(bottom=Side(style="thin", color="DDDDDD"))
RED_FILL = PatternFill("solid", fgColor="F8D7DA")
AMBER_FILL = PatternFill("solid", fgColor="FFF3CD")
GREEN_FILL = PatternFill("solid", fgColor="D4EDDA")

TIDY_COLUMNS = [
    "opportunity_id", "opportunity_name", "account_name", "industry", "owner_name", "region", "team", "stage",
    "stage_order", "status", "amount", "probability", "weighted_amount", "forecast_category", "lead_source",
    "opp_type", "created_date", "close_date", "close_month", "close_quarter", "days_in_stage", "cycle_days",
    "is_closed", "is_won", "closed_last_12m", "snapshot_date",
]


def tidy_frame(fact: pd.DataFrame, snapshot: str) -> pd.DataFrame:
    """Analysis-ready opportunity table used for Excel Data sheet and Power Query."""
    snap = pd.Timestamp(snapshot)
    t = fact.copy()
    t["closed_last_12m"] = ((t.close_date >= snap - pd.Timedelta(days=365)) & (t.close_date < snap) & t.is_closed) \
        .map({True: "Y", False: "N"})
    t["cycle_days"] = t.cycle_days.astype("Float64")
    return t[TIDY_COLUMNS].sort_values(["region", "owner_name", "opportunity_id"]).reset_index(drop=True)


def _header(ws, row, cols, start_col=1):
    for i, c in enumerate(cols):
        cell = ws.cell(row=row, column=start_col + i, value=c)
        cell.fill, cell.font = HEAD_FILL, HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _widths(ws, widths: dict):
    for col, w in widths.items():
        ws.column_dimensions[col].width = w


def _write_table(ws, df: pd.DataFrame, name: str, start_row: int = 1, start_col: int = 1, style="TableStyleMedium2"):
    _header(ws, start_row, list(df.columns), start_col)
    for r_i, row in enumerate(df.itertuples(index=False), start=start_row + 1):
        for c_i, v in enumerate(row, start=start_col):
            if isinstance(v, pd.Timestamp):
                v = v.to_pydatetime()
            elif v is pd.NA or (isinstance(v, float) and pd.isna(v)):
                v = None
            ws.cell(row=r_i, column=c_i, value=v)
    end_row = start_row + max(len(df), 1)
    ref = f"{get_column_letter(start_col)}{start_row}:{get_column_letter(start_col + len(df.columns) - 1)}{end_row}"
    tab = Table(displayName=name, ref=ref)
    tab.tableStyleInfo = TableStyleInfo(name=style, showRowStripes=True)
    ws.add_table(tab)
    return end_row


def _col(df: pd.DataFrame, name: str) -> str:
    return get_column_letter(list(df.columns).index(name) + 1)


def build(path: Path, snapshot: str, tidy: pd.DataFrame, m: dict, val_summary: pd.DataFrame,
          exceptions: pd.DataFrame, insights: list[dict], recon: dict, quota: pd.DataFrame,
          rules_meta: pd.DataFrame, mode_note: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    k = m["kpis"]
    wb = Workbook()

    # ------------------------------------------------------------------ README
    ws = wb.active
    ws.title = "README"
    ws["A1"] = f"{COMPANY} - Weekly Sales Pipeline Report"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"Snapshot: {snapshot} (Salesforce-style export drop). Synthetic data for portfolio purposes."
    ws["A2"].font = SUB_FONT
    lines = [
        ("How this file is produced", "Generated automatically by `python -m pipeline run`: ingest -> standardise -> "
                                      "25 SQL validation rules -> reconciliation -> model -> KPIs -> this report."),
        ("Build mode", mode_note),
        ("Summary KPIs", "Headline KPIs, weekly insights, and an owner lookup (pick an owner in the dropdown; XLOOKUP fills the scorecard)."),
        ("Pivot_Pipeline", "Open pipeline by stage x region."),
        ("Pivot_WinRate", "Win rate by owner for deals closed in the trailing 12 months."),
        ("Pivot_Attainment", "Closed Won vs quota by month and region, with attainment %."),
        ("Exceptions", "Every validation exception with owner, region and recommended action. Use the Status dropdown to track fixes."),
        ("Data", "Opportunity-grain table (tblData) - the source for all summaries; same file Power Query loads."),
        ("Quota", "Finance quota by owner-month (tblQuota)."),
        ("Definitions", "KPI formulas and validation rule catalogue."),
        ("Reconciliation", f"Bridge: {recon['bridge']['status']}; quota tie-out: {recon['quota']['status']}; "
                           f"row counts: {recon['rows']['status']} (overall {recon['overall']})."),
    ]
    for i, (a, b) in enumerate(lines, start=4):
        ws.cell(row=i, column=1, value=a).font = Font(bold=True)
        ws.cell(row=i, column=2, value=b).alignment = Alignment(wrap_text=True, vertical="top")
    _widths(ws, {"A": 26, "B": 110})

    # ------------------------------------------------------------------ Data
    wsd = wb.create_sheet("Data")
    n = _write_table(wsd, tidy, "tblData", style="TableStyleLight9")
    for name in ["amount", "weighted_amount"]:
        c = _col(tidy, name)
        for r in range(2, n + 1):
            wsd[f"{c}{r}"].number_format = MONEY
    for name in ["created_date", "close_date", "close_month", "snapshot_date"]:
        c = _col(tidy, name)
        for r in range(2, n + 1):
            wsd[f"{c}{r}"].number_format = "yyyy-mm-dd"
    wsd.freeze_panes = "A2"
    for i, cname in enumerate(tidy.columns, start=1):
        wsd.column_dimensions[get_column_letter(i)].width = 30 if cname in ("opportunity_name", "account_name") else 14
    last = n

    def rng(col):
        c = _col(tidy, col)
        return f"Data!${c}$2:${c}${last}"

    # ------------------------------------------------------------------ Quota
    wsq = wb.create_sheet("Quota")
    qd = quota[["owner_id", "owner_name", "region", "month", "quota"]].copy()
    qn = _write_table(wsq, qd, "tblQuota", style="TableStyleLight9")
    for r in range(2, qn + 1):
        wsq[f"D{r}"].number_format = "yyyy-mm-dd"
        wsq[f"E{r}"].number_format = MONEY
    _widths(wsq, {"A": 22, "B": 22, "C": 10, "D": 12, "E": 14})

    # ------------------------------------------------------------------ Summary KPIs
    s = wb.create_sheet("Summary KPIs", 1)
    s["A1"] = f"Pipeline summary - snapshot {snapshot}"
    s["A1"].font = TITLE_FONT
    s["A2"] = "Values computed by the pipeline; owner lookup below uses live XLOOKUP formulas."
    s["A2"].font = SUB_FONT
    kpi_rows = [
        ("Open pipeline", k["open_pipeline"], MONEY),
        ("Weighted pipeline", k["weighted_pipeline"], MONEY),
        ("Open deals", k["open_deals"], "#,##0"),
        ("Win rate (closed, trailing 12m)", k["win_rate_12m"], PCT),
        ("Average deal size (won, 12m)", k["avg_deal_size_12m"], MONEY),
        ("Average sales cycle days (won, 12m)", k["avg_cycle_days_12m"], "0.0"),
        (f"Pipeline coverage {k['coverage_horizon']} (target {COVERAGE_TARGET:.0f}x)", k["coverage"], '0.00"x"'),
        (f"Closed won {k['quarter']} QTD", k["closed_won_qtd"], MONEY),
        (f"Quota {k['quarter']}", k["quota_quarter"], MONEY),
        ("Quota attainment QTD", k["attainment_qtd"], PCT),
        ("Quota attainment YTD", k["attainment_ytd"], PCT),
        ("Forecast - commit (% of quarter quota)", k["forecast_commit_pct"], PCT),
        ("Forecast - best case (% of quarter quota)", k["forecast_best_case_pct"], PCT),
        ("New pipeline created (last 7 days)", k["new_pipeline_7d"], MONEY),
        ("Deals slipped (last 7 days)", k["slipped_deals_7d"], "#,##0"),
        ("Pursuit win rate (bid pursuits)", k["pursuit_win_rate"], PCT),
        ("Stale open deals (> 60 days no activity)", k["stale_deals"], "#,##0"),
    ]
    _header(s, 4, ["KPI", "Value"])
    for i, (label, val, fmt) in enumerate(kpi_rows, start=5):
        s.cell(row=i, column=1, value=label).border = THIN
        c = s.cell(row=i, column=2, value=None if pd.isna(val) else float(val))
        c.number_format, c.border = fmt, THIN
    cov_row = 5 + [r[0] for r in kpi_rows].index(next(r[0] for r in kpi_rows if r[0].startswith("Pipeline coverage")))
    s.conditional_formatting.add(f"B{cov_row}", CellIsRule(operator="lessThan", formula=[str(COVERAGE_TARGET)], fill=RED_FILL))
    s.conditional_formatting.add(f"B{cov_row}", CellIsRule(operator="greaterThanOrEqual", formula=[str(COVERAGE_TARGET)], fill=GREEN_FILL))

    r0 = 5 + len(kpi_rows) + 2
    s.cell(row=r0, column=1, value="Weekly insights").font = Font(bold=True, size=13, color=NAVY)
    for j, ins in enumerate(insights, start=1):
        c = s.cell(row=r0 + j, column=1, value=f"{j}. [{ins['topic']}] {ins['text']}")
        c.alignment = Alignment(wrap_text=True, vertical="top")
        s.merge_cells(start_row=r0 + j, start_column=1, end_row=r0 + j, end_column=4)
        s.row_dimensions[r0 + j].height = 32

    # owner scorecard table + XLOOKUP lookup
    own = m["by_owner"].copy()
    own = own[own.owner_name != "Unassigned"].sort_values("owner_name")
    reg_map = quota.drop_duplicates("owner_name").set_index("owner_name").region
    own.insert(1, "region", own.owner_name.map(reg_map).fillna(""))
    own = own[["owner_name", "region", "open_pipeline", "weighted_pipeline", "win_rate_12m", "closed_won_qtd",
               "quota_quarter", "attainment_qtd", "coverage", "stale_deals"]]
    oc = 7  # column G
    s.cell(row=4, column=oc, value="Owner scorecard (tblOwners)").font = Font(bold=True, size=13, color=NAVY)
    end = _write_table(s, own, "tblOwners", start_row=5, start_col=oc)
    fmts = [None, None, MONEY, MONEY, PCT, MONEY, MONEY, PCT, '0.00"x"', "#,##0"]
    for r in range(6, end + 1):
        for ci, fmt in enumerate(fmts):
            if fmt:
                s.cell(row=r, column=oc + ci).number_format = fmt
    att_col = get_column_letter(oc + 7)
    cov_col = get_column_letter(oc + 8)
    s.conditional_formatting.add(f"{att_col}6:{att_col}{end}", ColorScaleRule(
        start_type="num", start_value=0.5, start_color="F8D7DA", mid_type="num", mid_value=0.9, mid_color="FFF3CD",
        end_type="num", end_value=1.1, end_color="D4EDDA"))
    s.conditional_formatting.add(f"{cov_col}6:{cov_col}{end}", CellIsRule(operator="lessThan", formula=[str(COVERAGE_TARGET)], fill=RED_FILL))

    lk = r0 + len(insights) + 2
    s.cell(row=lk, column=1, value="Owner lookup").font = Font(bold=True, size=13, color=NAVY)
    s.cell(row=lk + 1, column=1, value="Select owner ->")
    sel = s.cell(row=lk + 1, column=2, value=own.owner_name.iloc[0])
    sel.fill = AMBER_FILL
    names_rng = f"$G$6:$G${end}"
    dv = DataValidation(type="list", formula1=f"={names_rng}", allow_blank=False, showDropDown=False)
    dv.promptTitle, dv.prompt = "Owner", "Pick a sales owner"
    s.add_data_validation(dv)
    dv.add(sel.coordinate)
    lookups = [("Region", 1, None), ("Open pipeline", 2, MONEY), ("Weighted pipeline", 3, MONEY),
               ("Win rate (12m)", 4, PCT), (f"Closed won {k['quarter']}", 5, MONEY), ("Quarter quota", 6, MONEY),
               ("Attainment QTD", 7, PCT), ("Coverage", 8, '0.00"x"'), ("Stale deals", 9, "#,##0")]
    for i, (label, off, fmt) in enumerate(lookups, start=lk + 2):
        col = get_column_letter(oc + off)
        s.cell(row=i, column=1, value=label)
        c = s.cell(row=i, column=2, value=f'=_xlfn.XLOOKUP($B${lk + 1},$G$6:$G${end},${col}$6:${col}${end},"not found")')
        if fmt:
            c.number_format = fmt
    _widths(s, {"A": 48, "B": 18, "C": 4, "D": 4, "E": 4, "F": 4, "G": 22, "H": 9, "I": 15, "J": 15, "K": 11,
                "L": 15, "M": 15, "N": 12, "O": 10, "P": 9})
    s.freeze_panes = "A4"

    # ------------------------------------------------------------------ Pivot_Pipeline (formula pivot)
    p = wb.create_sheet("Pivot_Pipeline")
    p["A1"] = "Open pipeline by stage x region"
    p["A1"].font = TITLE_FONT
    p["A2"] = "SUMIFS over the Data sheet (status = Open). Replaced by a live PivotTable when built with Excel."
    p["A2"].font = SUB_FONT
    regions = [r for r in REGIONS if r in set(tidy.region)] + [r for r in sorted(set(tidy.region)) if r not in REGIONS]
    _header(p, 4, ["Stage"] + regions + ["Total"])
    for i, st in enumerate(OPEN_STAGES, start=5):
        p.cell(row=i, column=1, value=st)
        for j, rg in enumerate(regions, start=2):
            c = p.cell(row=i, column=j, value=f'=SUMIFS({rng("amount")},{rng("stage")},$A{i},{rng("region")},{get_column_letter(j)}$4,{rng("status")},"Open")')
            c.number_format = MONEY
        tc = p.cell(row=i, column=len(regions) + 2, value=f"=SUM(B{i}:{get_column_letter(len(regions) + 1)}{i})")
        tc.number_format, tc.font = MONEY, Font(bold=True)
    tr = 5 + len(OPEN_STAGES)
    p.cell(row=tr, column=1, value="Total").font = Font(bold=True)
    for j in range(2, len(regions) + 3):
        cl = get_column_letter(j)
        c = p.cell(row=tr, column=j, value=f"=SUM({cl}5:{cl}{tr - 1})")
        c.number_format, c.font = MONEY, Font(bold=True)
    p.conditional_formatting.add(f"B5:{get_column_letter(len(regions) + 1)}{tr - 1}", ColorScaleRule(
        start_type="min", start_color="FFFFFF", end_type="max", end_color="6AABF1"))
    _widths(p, {"A": 24, **{get_column_letter(j): 15 for j in range(2, len(regions) + 3)}})

    # ------------------------------------------------------------------ Pivot_WinRate
    w = wb.create_sheet("Pivot_WinRate")
    w["A1"] = "Win rate by owner (deals closed in the trailing 12 months)"
    w["A1"].font = TITLE_FONT
    w["A2"] = "COUNTIFS over the Data sheet; win rate = won / (won + lost)."
    w["A2"].font = SUB_FONT
    _header(w, 4, ["Owner", "Region", "Won", "Lost", "Win rate"])
    owners = own[["owner_name", "region"]].values.tolist()
    for i, (o_name, o_reg) in enumerate(owners, start=5):
        w.cell(row=i, column=1, value=o_name)
        w.cell(row=i, column=2, value=o_reg)
        w.cell(row=i, column=3, value=f'=COUNTIFS({rng("owner_name")},$A{i},{rng("status")},"Won",{rng("closed_last_12m")},"Y")')
        w.cell(row=i, column=4, value=f'=COUNTIFS({rng("owner_name")},$A{i},{rng("status")},"Lost",{rng("closed_last_12m")},"Y")')
        c = w.cell(row=i, column=5, value=f'=IFERROR(C{i}/(C{i}+D{i}),"")')
        c.number_format = PCT
    we = 4 + len(owners)
    w.cell(row=we + 1, column=1, value="All owners").font = Font(bold=True)
    w.cell(row=we + 1, column=3, value=f"=SUM(C5:C{we})")
    w.cell(row=we + 1, column=4, value=f"=SUM(D5:D{we})")
    c = w.cell(row=we + 1, column=5, value=f'=IFERROR(C{we + 1}/(C{we + 1}+D{we + 1}),"")')
    c.number_format = PCT
    w.conditional_formatting.add(f"E5:E{we}", ColorScaleRule(start_type="min", start_color="F8D7DA",
                                                             mid_type="percentile", mid_value=50, mid_color="FFFFFF",
                                                             end_type="max", end_color="D4EDDA"))
    _widths(w, {"A": 22, "B": 10, "C": 9, "D": 9, "E": 11})

    # ------------------------------------------------------------------ Pivot_Attainment
    a = wb.create_sheet("Pivot_Attainment")
    a["A1"] = "Closed Won vs quota by month and region"
    a["A1"].font = TITLE_FONT
    a["A2"] = "Closed won = SUMIFS on Data (status Won, close_month); quota = SUMIFS on the Quota sheet."
    a["A2"].font = SUB_FONT
    months = sorted(set(quota.month[quota.month <= pd.Timestamp(snapshot)]))
    hdr = ["Month"]
    for rg in regions:
        if rg == "Unassigned":
            continue
        hdr += [f"{rg} won", f"{rg} quota", f"{rg} att%"]
    hdr += ["Total won", "Total quota", "Total att%"]
    _header(a, 4, hdr)
    q_month, q_reg, q_amt = "Quota!$D$2:$D$%d" % qn, "Quota!$C$2:$C$%d" % qn, "Quota!$E$2:$E$%d" % qn
    for i, mo in enumerate(months, start=5):
        c = a.cell(row=i, column=1, value=pd.Timestamp(mo).to_pydatetime())
        c.number_format = "mmm yyyy"
        col = 2
        won_cells, quota_cells = [], []
        for rg in regions:
            if rg == "Unassigned":
                continue
            wc = a.cell(row=i, column=col, value=f'=SUMIFS({rng("amount")},{rng("status")},"Won",{rng("close_month")},$A{i},{rng("region")},"{rg}")')
            qc = a.cell(row=i, column=col + 1, value=f'=SUMIFS({q_amt},{q_month},$A{i},{q_reg},"{rg}")')
            pc = a.cell(row=i, column=col + 2, value=f'=IFERROR({get_column_letter(col)}{i}/{get_column_letter(col + 1)}{i},"")')
            wc.number_format = qc.number_format = MONEY
            pc.number_format = PCT
            won_cells.append(f"{get_column_letter(col)}{i}")
            quota_cells.append(f"{get_column_letter(col + 1)}{i}")
            col += 3
        a.cell(row=i, column=col, value="=" + "+".join(won_cells)).number_format = MONEY
        a.cell(row=i, column=col + 1, value="=" + "+".join(quota_cells)).number_format = MONEY
        a.cell(row=i, column=col + 2, value=f'=IFERROR({get_column_letter(col)}{i}/{get_column_letter(col + 1)}{i},"")').number_format = PCT
    last_a = 4 + len(months)
    for j, h in enumerate(hdr, start=1):
        if h.endswith("att%"):
            cl = get_column_letter(j)
            a.conditional_formatting.add(f"{cl}5:{cl}{last_a}", CellIsRule(operator="lessThan", formula=["0.8"], fill=RED_FILL))
            a.conditional_formatting.add(f"{cl}5:{cl}{last_a}", CellIsRule(operator="between", formula=["0.8", "0.9999"], fill=AMBER_FILL))
            a.conditional_formatting.add(f"{cl}5:{cl}{last_a}", CellIsRule(operator="greaterThanOrEqual", formula=["1"], fill=GREEN_FILL))
        a.column_dimensions[get_column_letter(j)].width = 13
    a.freeze_panes = "B5"

    # ------------------------------------------------------------------ Exceptions
    e = wb.create_sheet("Exceptions")
    ex = exceptions.copy()
    ex["fix_status"] = "Open"
    en = _write_table(e, ex, "tblExceptions", style="TableStyleMedium3")
    sc = _col(ex, "fix_status")
    dv2 = DataValidation(type="list", formula1='"Open,In progress,Fixed in Salesforce,Accepted / won\'t fix"', allow_blank=True)
    e.add_data_validation(dv2)
    dv2.add(f"{sc}2:{sc}{max(en, 2)}")
    sev = _col(ex, "severity")
    e.conditional_formatting.add(f"A2:{get_column_letter(len(ex.columns))}{max(en, 2)}",
                                 FormulaRule(formula=[f'${sev}2="BLOCK"'], fill=RED_FILL))
    for i, cname in enumerate(ex.columns, start=1):
        e.column_dimensions[get_column_letter(i)].width = {"issue_detail": 60, "recommended_action": 60,
                                                           "account_name": 28, "owner_email": 30}.get(cname, 16)
    e.freeze_panes = "A2"

    # ------------------------------------------------------------------ Definitions
    d = wb.create_sheet("Definitions")
    d["A1"] = "KPI definitions"
    d["A1"].font = TITLE_FONT
    defs = [
        ("Open pipeline", "SUM(Amount) of opportunities in an open stage (Prospecting..Negotiation/Review)."),
        ("Weighted pipeline", "SUM(Amount x stage default probability / 100) for open opportunities."),
        ("Win rate", "Closed Won / (Closed Won + Closed Lost), count of deals closed in the trailing 12 months."),
        ("Average deal size", "AVERAGE(Amount) of Closed Won deals in the trailing 12 months."),
        ("Average sales cycle", "AVERAGE(CloseDate - CreatedDate) in days for Closed Won deals in the trailing 12 months."),
        ("Stage conversion", "Deals reaching stage n+1 / deals that reached stage n and have left it (created in last 12 months)."),
        ("Stage ageing", "Days since the opportunity entered its current stage (from OpportunityHistory)."),
        ("Pipeline coverage", "Open pipeline closing in current month + next 2 / (quota for those months - closed won already)."),
        ("Quota attainment", "Closed Won amount / quota for the same owner(s) and period."),
        ("Forecast commit", "Closed won QTD + open Commit-category deals closing in the quarter; best case adds Best Case deals."),
        ("Slipped deal", "Open deal whose CloseDate was moved later during the last 7 days."),
        ("Stale deal", "Open deal with no activity (LastActivityDate) for more than 60 days."),
        ("Pursuit win rate", "Won / (Won + Lost) for Pursuit__c records with Bid_Decision__c = Bid on closed opportunities."),
        ("Anomaly", "Week-over-week change more than 2 standard deviations from the trailing 12-week mean change."),
    ]
    _header(d, 3, ["KPI", "Definition / formula"])
    for i, (kk, vv) in enumerate(defs, start=4):
        d.cell(row=i, column=1, value=kk).font = Font(bold=True)
        d.cell(row=i, column=2, value=vv).alignment = Alignment(wrap_text=True)
    r = 4 + len(defs) + 2
    d.cell(row=r, column=1, value="Validation rules").font = TITLE_FONT
    rm = rules_meta.merge(val_summary[["rule_id", "exceptions", "status"]], on="rule_id", how="left")
    _write_table(d, rm, "tblRules", start_row=r + 1)
    _widths(d, {"A": 26, "B": 40, "C": 18, "D": 10, "E": 70, "F": 12, "G": 10})

    wb.calculation.fullCalcOnLoad = True
    order = ["README", "Summary KPIs", "Pivot_Pipeline", "Pivot_WinRate", "Pivot_Attainment", "Exceptions", "Data",
             "Quota", "Definitions"]
    wb._sheets = [wb[nm] for nm in order]
    wb.save(path)
    return path
