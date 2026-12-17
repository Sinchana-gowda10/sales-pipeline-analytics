"""Orchestrates one weekly refresh:
ingest -> standardise -> validate -> reconcile -> model -> metrics -> outputs -> distribution -> run log.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import distribution, excel_com, excel_report, insights as insights_mod, metrics, reconcile, site, tableau
from .config import Paths
from .ingest import load_snapshot
from .model import build_model
from .validate import enrich, load_rules, run_rules

RUN_HISTORY_COLS = [
    "run_started_utc", "snapshot", "rows_in", "rows_out", "rules_total", "rules_passed", "rules_failed",
    "block_exceptions", "warn_exceptions", "exceptions_total", "bridge_status", "quota_status", "rowcount_status",
    "reconciliation_status", "excel_mode", "duration_seconds", "git_commit",
]


def _git_commit(root: Path) -> str:
    sha = os.environ.get("GITHUB_SHA")
    if sha:
        return sha[:7]
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, text=True,
                              timeout=10).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _prepare(paths: Paths, snapshot: str, rules):
    raw, clean, std_log = load_snapshot(paths.raw, snapshot)
    exc, summ = run_rules(clean, snapshot, rules)
    model = build_model(clean, exc, snapshot)
    return raw, clean, std_log, exc, summ, model


def _write_csv(df: pd.DataFrame, path: Path, index: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=index, encoding="utf-8", lineterminator="\n")


def _exceptions_xlsx(path: Path, exc: pd.DataFrame, summ: pd.DataFrame):
    by_owner = (exc.groupby(["owner_name", "region", "owner_email", "severity"]).size().unstack(fill_value=0)
                .reindex(columns=["BLOCK", "WARN"], fill_value=0).reset_index())
    by_owner["total"] = by_owner.BLOCK + by_owner.WARN
    by_owner = by_owner.sort_values("total", ascending=False)
    by_rule = summ[["rule_id", "rule_name", "object", "severity", "description", "exceptions", "status"]]
    owner_rule = exc.pivot_table(index=["owner_name", "region"], columns="rule_id", values="record_id",
                                 aggfunc="count", fill_value=0).reset_index()
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        exc.to_excel(xw, sheet_name="Exceptions", index=False)
        by_rule.to_excel(xw, sheet_name="Summary by rule", index=False)
        by_owner.to_excel(xw, sheet_name="Summary by owner", index=False)
        owner_rule.to_excel(xw, sheet_name="Owner x rule", index=False)
        for ws in xw.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for col in ws.columns:
                width = min(60, max(10, max(len(str(c.value or "")) for c in col[:200]) + 2))
                ws.column_dimensions[col[0].column_letter].width = width


def _upsert_history(path: Path, row: dict) -> pd.DataFrame:
    df = pd.read_csv(path, keep_default_na=False, na_values=[""]) if path.exists() else pd.DataFrame()
    if len(df):
        df = df[df.snapshot.astype(str) != row["snapshot"]]
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True).sort_values("snapshot")
    _write_csv(df, path)
    return df


def run_snapshot(snapshot: str, paths: Paths | None = None, excel: str = "auto", build_site: bool = True,
                 publish_latest: bool = True, verbose: bool = True) -> dict:
    paths = paths or Paths()
    t0 = time.perf_counter()
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    log = (lambda *a: print(*a, flush=True)) if verbose else (lambda *a: None)
    snaps = paths.snapshots()
    if snapshot not in snaps:
        raise SystemExit(f"Snapshot {snapshot} not found under {paths.raw}. Available: {snaps}")
    rules = load_rules()

    # 1-4. ingest, standardise, validate, model (current + prior week for the bridge)
    raw, clean, std_log, exc_raw, summ, model = _prepare(paths, snapshot, rules)
    log(f"[{snapshot}] ingested {sum(len(v) for v in raw.values()):,} rows; "
        f"{int((summ.exceptions > 0).sum())}/{len(summ)} rules raised exceptions")
    prior_snap = snaps[snaps.index(snapshot) - 1] if snaps.index(snapshot) > 0 else None
    prior_model, prior_raw_ids = None, None
    if prior_snap:
        p_raw, _, _, _, _, prior_model = _prepare(paths, prior_snap, rules)
        prior_raw_ids = set(p_raw["Opportunity"].Id)
    exc = enrich(exc_raw, clean)

    # 5. reconcile
    bridge, bridge_detail, b_info = reconcile.pipeline_bridge(prior_model, model, prior_raw_ids,
                                                              set(raw["Opportunity"].Id))
    quota_t, q_info = reconcile.quota_tieout(model, clean["Quota"])
    rows_t, r_info = reconcile.row_counts(model)
    overall = reconcile.overall_status(b_info["status"], q_info["status"], r_info["status"])
    recon = {"bridge": b_info, "quota": q_info, "rows": r_info, "overall": overall}
    log(f"[{snapshot}] reconciliation: bridge {b_info['status']}, quota {q_info['status']}, "
        f"rows {r_info['status']} -> {overall}")

    # 6. metrics + insights
    m = metrics.compute(model)
    ins = insights_mod.generate(m, bridge if prior_model is not None else None, summ)

    # 7. outputs
    out = paths.out
    d = snapshot
    _write_csv(exc, out / "exceptions" / f"exceptions_{d}.csv")
    _exceptions_xlsx(out / "exceptions" / f"exceptions_{d}.xlsx", exc, summ)
    _write_csv(summ, out / "validation" / f"validation_summary_{d}.csv")
    _write_csv(bridge, out / "reconciliation" / f"pipeline_bridge_{d}.csv")
    if len(bridge_detail):
        _write_csv(bridge_detail, out / "reconciliation" / f"pipeline_bridge_detail_{d}.csv")
    _write_csv(quota_t, out / "reconciliation" / f"quota_tieout_{d}.csv")
    _write_csv(rows_t, out / "reconciliation" / f"row_counts_{d}.csv")
    (out / "reconciliation" / f"reconciliation_{d}.json").write_text(json.dumps(recon, indent=2, default=str), encoding="utf-8")
    _write_csv(model.fact, out / "model" / d / "fact_opportunity.csv")
    _write_csv(model.quota, out / "model" / d / "quota_owner_month.csv")
    for name in ["by_stage", "by_region", "by_owner", "by_industry", "by_lead_source", "conversion", "weekly",
                 "monthly", "monthly_region", "slipped"]:
        _write_csv(m[name], out / "metrics" / d / f"{name}.csv")
    _write_csv(m["ageing"], out / "metrics" / d / "ageing.csv", index=True)
    _write_csv(m["by_stage_region"], out / "metrics" / d / "by_stage_region.csv", index=True)
    (out / "metrics" / d / "kpis.json").write_text(json.dumps(m["kpis"], indent=2, default=str), encoding="utf-8")
    (out / "insights").mkdir(parents=True, exist_ok=True)
    (out / "insights" / f"insights_{d}.md").write_text(
        f"# Weekly insights - snapshot {d}\n\n" + "\n".join(f"{i}. **{x['topic']}** - {x['text']}"
                                                         for i, x in enumerate(ins, 1)) + "\n", encoding="utf-8")
    tidy = excel_report.tidy_frame(model.fact, d)
    _write_csv(tidy, out / "tidy" / f"pipeline_tidy_{d}.csv")

    is_latest = snapshot == snaps[-1]
    if is_latest and publish_latest:
        _write_csv(tidy, out / "tidy" / "pipeline_tidy_latest.csv")
        _write_csv(model.quota, out / "tidy" / "quota_owner_month_latest.csv")

    blk = int(summ[summ.severity == "BLOCK"].exceptions.sum())
    wrn = int(summ[summ.severity == "WARN"].exceptions.sum())
    k = m["kpis"]
    hist = _upsert_history(out / "kpi_history.csv", dict(
        snapshot=d, open_pipeline=k["open_pipeline"], open_deals=k["open_deals"],
        weighted_pipeline=k["weighted_pipeline"], coverage=round(k["coverage"], 4),
        win_rate_12m=round(k["win_rate_12m"], 4), attainment_qtd=round(k["attainment_qtd"], 4),
        avg_cycle_days_12m=round(k["avg_cycle_days_12m"], 2), new_pipeline_7d=k["new_pipeline_7d"],
        slipped_deals_7d=k["slipped_deals_7d"], block_exceptions=blk, warn_exceptions=wrn, recon_status=overall))

    # Excel report: openpyxl always, then Excel COM upgrade if available
    report = out / "reports" / f"Sales_Pipeline_Report_{d}.xlsx"
    rules_meta = pd.DataFrame([dict(rule_id=r.rule_id, rule_name=r.name, object=r.object, severity=r.severity,
                                    description=r.description) for r in rules])
    com_ok, com_msg = False, "Excel COM skipped (--excel openpyxl)"
    if excel in ("auto", "com"):
        com_ok = excel_com.excel_available()
        com_msg = "pending" if com_ok else "Microsoft Excel (COM) not available on this machine"
    mode_note = ("Excel COM automation: live Power Query query + real PivotTables + slicers" if com_ok else
                 "openpyxl fallback: Tables, SUMIFS/COUNTIFS pivot-style grids, XLOOKUP, data validation and "
                 "conditional formatting. Power Query M code is in powerquery/*.pq. " + com_msg)
    excel_report.build(report, d, tidy, m, summ, exc, ins, recon, model.quota, rules_meta, mode_note)
    excel_mode = "openpyxl"
    if com_ok:
        ok, com_msg = excel_com.upgrade(report, out / "tidy" / f"pipeline_tidy_{d}.csv")
        excel_mode = "excel-com" if ok else "openpyxl (COM failed)"
        if not ok:  # rebuild clean openpyxl version with an honest note
            excel_report.build(report, d, tidy, m, summ, exc, ins, recon, model.quota, rules_meta,
                               "openpyxl fallback after Excel COM error: " + com_msg)
    log(f"[{snapshot}] Excel report: {excel_mode} ({com_msg})")

    # Tableau + site (latest snapshot only)
    if is_latest and publish_latest:
        tableau.build(model, paths.tableau)
        if build_site:
            site.build(paths.site, d, m, ins, summ, exc, recon, hist)

    # 8. distribution package
    pkg = distribution.package(out / "distribution" / d, d, report, out / "exceptions" / f"exceptions_{d}.xlsx",
                               out / "exceptions" / f"exceptions_{d}.csv", m, ins, recon, summ)

    # 9. run log
    duration = round(time.perf_counter() - t0, 2)
    rows_in = int(sum(len(v) for v in raw.values()))
    rows_out = int(len(model.fact) + len(model.history) + len(model.pursuit) + len(model.quota) + len(clean["Account"]))
    run_row = dict(run_started_utc=started, snapshot=d, rows_in=rows_in, rows_out=rows_out, rules_total=len(summ),
                   rules_passed=int((summ.exceptions == 0).sum()), rules_failed=int((summ.exceptions > 0).sum()),
                   block_exceptions=blk, warn_exceptions=wrn, exceptions_total=int(len(exc)),
                   bridge_status=b_info["status"], quota_status=q_info["status"], rowcount_status=r_info["status"],
                   reconciliation_status=overall, excel_mode=excel_mode, duration_seconds=duration,
                   git_commit=_git_commit(paths.root))
    rh = out / "run_history.csv"
    pd.DataFrame([run_row])[RUN_HISTORY_COLS].to_csv(rh, mode="a", header=not rh.exists(), index=False,
                                                    encoding="utf-8", lineterminator="\n")
    log(f"[{snapshot}] done in {duration}s: {len(exc)} exceptions ({blk} BLOCK, {wrn} WARN); package -> "
        f"{pkg['pdf'].parent}")
    return dict(snapshot=d, run=run_row, recon=recon, kpis=k, insights=ins, std_log=std_log, summary=summ,
                package=pkg, report=report, metrics=m, model=model, exceptions=exc)
