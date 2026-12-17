"""Metric math on hand-checkable inputs."""
from __future__ import annotations

import math

import pandas as pd
import pytest

from pipeline import metrics
from pipeline.model import build_model
from pipeline.validate import run_rules
from tests.conftest import SNAP


def test_win_rate():
    assert metrics.win_rate(3, 1) == 0.75
    assert metrics.win_rate(0, 4) == 0.0
    assert math.isnan(metrics.win_rate(0, 0))


def test_weighted_pipeline():
    assert metrics.weighted_pipeline([100_000, 50_000, 20_000], [10, 60, 80]) == pytest.approx(10_000 + 30_000 + 16_000)


def test_coverage():
    # 30M pipeline against 12M quota of which 2M already won -> 3.0x
    assert metrics.coverage(30e6, 12e6, 2e6) == pytest.approx(3.0)
    assert math.isnan(metrics.coverage(5e6, 1e6, 1e6))  # nothing left to cover


def test_attainment():
    assert metrics.attainment(90_000, 100_000) == pytest.approx(0.9)
    assert math.isnan(metrics.attainment(10, 0))


def test_stage_conversion():
    # 4 deals: won (reached 5), lost at Qualification (max 1), open at Needs Analysis (max 2), lost at Prospecting (0)
    mx = pd.Series([5, 1, 2, 0])
    still_open = pd.Series([False, False, True, False])
    c = metrics.stage_conversion(mx, still_open).set_index("from_stage")
    # Prospecting: reached 4, all decided, 3 reached Qualification
    assert c.loc["Prospecting", "conversion"] == pytest.approx(3 / 4)
    # Qualification: reached 3, decided 3, 2 reached Needs Analysis
    assert c.loc["Qualification", "conversion"] == pytest.approx(2 / 3)
    # Needs Analysis: reached 2, open one excluded -> decided 1, converted 1
    assert c.loc["Needs Analysis", "decided"] == 1
    assert c.loc["Needs Analysis", "conversion"] == pytest.approx(1.0)


def test_kpis_on_model(clean_tables):
    exc, _ = run_rules(clean_tables, SNAP)
    model = build_model(clean_tables, exc, SNAP)
    m = metrics.compute(model)
    k = m["kpis"]
    # open: O1 Prospecting 50k (10%), O4 Negotiation 60k (80%), O5 Needs Analysis 45k (40%)
    assert k["open_pipeline"] == pytest.approx(155_000)
    assert k["open_deals"] == 3
    assert k["weighted_pipeline"] == pytest.approx(5_000 + 48_000 + 18_000)
    # closed in last 12 months: O2 won, O3 lost
    assert k["win_rate_12m"] == pytest.approx(0.5)
    assert k["avg_deal_size_12m"] == pytest.approx(40_000)
    assert k["avg_cycle_days_12m"] == pytest.approx(90)  # created 100d ago, closed 10d ago
    # Dec closed won 40k vs Dec quota 190k; horizon Dec-Feb quota = 380k (Feb has no quota rows)
    assert k["attainment_qtd"] == pytest.approx(40_000 / 190_000)
    assert k["coverage"] == pytest.approx(155_000 / (380_000 - 40_000))
    by_stage = m["by_stage"].set_index("stage")
    assert by_stage.loc["Negotiation/Review", "amount"] == 60_000
