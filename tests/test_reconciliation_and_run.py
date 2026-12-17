"""Reconciliation tie-outs and end-to-end idempotent re-run on a small generated dataset."""
from __future__ import annotations

import hashlib

import pandas as pd
import pytest

from pipeline import reconcile
from pipeline.ingest import load_snapshot
from pipeline.model import build_model
from pipeline.run import run_snapshot
from pipeline.validate import run_rules
from tests.conftest import SNAP


def _prepare(paths, snap):
    raw, clean, _ = load_snapshot(paths.raw, snap)
    exc, _ = run_rules(clean, snap)
    return raw, clean, build_model(clean, exc, snap)


def test_generated_drops_exist(small_paths):
    assert small_paths.snapshots() == ["2026-11-23", "2026-11-30", "2026-12-07", "2026-12-14"]


@pytest.mark.parametrize("prior,current", [("2026-11-23", "2026-11-30"), ("2026-11-30", "2026-12-07"),
                                           ("2026-12-07", "2026-12-14")])
def test_bridge_ties_out(small_paths, prior, current):
    p_raw, _, p_model = _prepare(small_paths, prior)
    c_raw, _, c_model = _prepare(small_paths, current)
    bridge, detail, info = reconcile.pipeline_bridge(p_model, c_model, set(p_raw["Opportunity"].Id),
                                                     set(c_raw["Opportunity"].Id))
    assert info["status"] == "PASS"
    b = bridge.set_index("line").amount
    movements = b[["New opportunities", "Closed Won", "Closed Lost", "Amount changes", "Reopened",
                   "Released from quarantine", "Moved to quarantine", "Removed from export"]].sum()
    assert b["Opening open pipeline"] + movements == pytest.approx(b["Actual closing pipeline"], abs=0.01)
    assert b["Difference"] == pytest.approx(0, abs=0.01)
    # every opportunity is classified exactly once
    assert detail.opportunity_id.is_unique
    assert b["New opportunities"] > 0 and b["Closed Won"] <= 0 and b["Closed Lost"] <= 0


def test_bridge_detects_break(small_paths):
    """A duplicated row in the current model must surface as an unexplained difference (FAIL)."""
    p_raw, _, p_model = _prepare(small_paths, "2026-12-07")
    c_raw, _, c_model = _prepare(small_paths, "2026-12-14")
    dup = c_model.fact[c_model.fact.status == "Open"].iloc[[0]]
    c_model.fact = pd.concat([c_model.fact, dup], ignore_index=True)
    bridge, _, info = reconcile.pipeline_bridge(p_model, c_model, set(p_raw["Opportunity"].Id),
                                                set(c_raw["Opportunity"].Id))
    assert info["status"] == "FAIL"
    assert bridge.set_index("line").amount["Difference"] == pytest.approx(float(dup.amount.iloc[0]))


def test_row_counts_tie_out(small_paths):
    _, _, model = _prepare(small_paths, SNAP)
    df, info = reconcile.row_counts(model)
    assert df.ties_out.all()
    assert info["status"] in ("PASS", "WARN")


def test_quota_tieout_control_total(small_paths):
    _, clean, model = _prepare(small_paths, SNAP)
    t, info = reconcile.quota_tieout(model, clean["Quota"])
    assert info["control_difference"] == pytest.approx(0, abs=0.01)
    # the generator drops one LATAM quota row on purpose -> some closed won is unmatched
    assert info["status"] in ("WARN", "PASS")
    assert set(t.match) <= {"matched", "closed won without quota row", "quota without closed won"}


def _digest(folder):
    out = {}
    for p in sorted(folder.rglob("*.csv")):
        if p.name == "run_history.csv":
            continue
        out[str(p.relative_to(folder))] = hashlib.md5(p.read_bytes()).hexdigest()
    return out


def test_idempotent_rerun(small_paths):
    r1 = run_snapshot(SNAP, small_paths, excel="openpyxl", verbose=False)
    d1 = _digest(small_paths.out)
    t1 = _digest(small_paths.tableau)
    r2 = run_snapshot(SNAP, small_paths, excel="openpyxl", verbose=False)
    d2 = _digest(small_paths.out)
    assert d1 == d2, "outputs changed between identical runs"
    assert t1 == _digest(small_paths.tableau)
    assert r1["kpis"] == r2["kpis"]
    hist = pd.read_csv(small_paths.out / "kpi_history.csv")
    assert (hist.snapshot == SNAP).sum() == 1  # upsert, not duplicate
    runs = pd.read_csv(small_paths.out / "run_history.csv")
    assert len(runs) >= 2 and runs.rules_total.iloc[-1] == 25
    pkg = r2["package"]
    for key in ["report", "exceptions_xlsx", "pdf", "eml", "txt"]:
        assert pkg[key].exists() and pkg[key].stat().st_size > 0
    assert (small_paths.site / "index.html").exists()
    assert (small_paths.tableau / "tableau_pipeline.csv").exists()
