# Build report: Sales Pipeline Analytics & Automated Reporting

All figures below were measured on the build machine on 2026-12-17. The data is synthetic and uses a
Salesforce-style schema. Nothing here is estimated unless it is labelled as an estimate.

## Links and repository status

| Item | Result |
|---|---|
| Repository | https://github.com/Sinchana-gowda10/sales-pipeline-analytics (public; description, homepage and 17 topics set) |
| Live dashboard URL | https://sinchana-gowda10.github.io/sales-pipeline-analytics/. **Not live yet (HTTP 404).** Pages is enabled with `build_type = workflow` (source: GitHub Actions), but the workflow file could not be pushed (see below), so nothing has been deployed |
| Release | v1.0.0, https://github.com/Sinchana-gowda10/sales-pipeline-analytics/releases/tag/v1.0.0, with the sample Excel report and PDF summary attached |
| Workflow run status | **Not run.** The push of `.github/workflows/weekly-refresh.yml` was rejected by GitHub: `refusing to allow an OAuth App to create or update workflow ... without workflow scope`. The gh/Git credentials on this machine only have the `gist, read:org, repo` scopes. The workflow is committed locally as the next commit, ready to push |
| Commits pushed | 14 (13 build commits + this report). 1 more (the workflow) is ready locally, for 15 in total |
| Contributors API | `[{"login":"Sinchana-gowda10","contributions":13}]` (checked after the first push; only Sinchana-gowda10) |
| Attribution check | `git log` scanned for `Co-Authored`, `Claude`, `anthropic`: 0 matches. All commits are authored by `Sinchana H M <sinchanagowda2016@gmail.com>` (repo-local config; global config untouched) |
| Secret scan | Tracked files, full history (`git log -p`) and ignored folders scanned for the four required credential patterns (AWS access-key-id prefix, AWS secret-key setting name, PEM private-key header, password assignment). No secrets found. The only match after the report was pushed was this table row, which quoted the patterns literally; it was reworded in the follow-up commit |

## Excel COM and Playwright

- **Excel COM: not available. The openpyxl fallback was used.** Creating `Excel.Application` failed with
  `REGDB_E_CLASSNOTREG` because Microsoft Excel is not installed.
  - The reports in `outputs/` and `samples/` were built with openpyxl. They contain Excel Tables, SUMIFS and
    COUNTIFS pivot-style grids, an XLOOKUP owner lookup, data-validation dropdowns, conditional formatting,
    and the 9 sheets README, Summary KPIs, Pivot_Pipeline, Pivot_WinRate, Pivot_Attainment, Exceptions,
    Data, Quota and Definitions.
  - **No live PivotTables or Power Query queries were created.** The M code is in `powerquery/*.pq`, with
    manual loading steps.
  - `pipeline/excel_com.py` (Queries.Add, PivotCaches, slicers, RefreshAll) is wired in and runs
    automatically where Excel exists, but it has **not been run on this machine**.
  - Formulas are stored with `fullCalcOnLoad`, so Excel computes them on open. They were not evaluated
    on this machine.
- **Playwright: worked.** Headless Chromium 160 produced `docs/images/dashboard_top.png`,
  `dashboard_full.png`, `dashboard_emea.png` (region filter clicked) and `dashboard_full_dark.png`.

## Data volumes (seed 42)

10,000 opportunities were created between 2024-10-01 and 2026-12-13. The first quarter is a warm-up, so
reporting history from Jan 2025 starts at steady state. Raw rows per weekly drop:

| Object | 2026-11-23 | 2026-11-30 | 2026-12-07 | 2026-12-14 |
|---|---|---|---|---|
| Account | 1,500 | 1,500 | 1,500 | 1,500 |
| User | 45 | 45 | 45 | 45 |
| Opportunity | 9,756 | 9,845 | 9,912 | 10,013 |
| OpportunityHistory | 40,656 | 41,100 | 41,545 | 41,993 |
| Pursuit__c | 1,148 | 1,164 | 1,179 | 1,190 |
| Quota | 1,055 | 1,055 | 1,055 | 1,052 |
| **Total rows in** | 54,160 | 54,709 | 55,236 | 55,793 |
| Rows out (model) | 53,288 | 53,835 | 54,382 | 54,989 |
| New opportunities in bridge | (first drop) | 86 | 68 | 102 |

The 45 users are 40 reps (NA 14, EMEA 12, APAC 8, LATAM 6), 4 managers and 1 VP. Quotas cover Jan 2025
to Mar 2027.

## Validation

There are 25 rules: 7 BLOCK (quarantine) and 18 WARN (flag). Exceptions per rule per snapshot:

| Rule | Severity | 11-23 | 11-30 | 12-07 | 12-14 |
|---|---|---|---|---|---|
| R01 OPP_ID_UNIQUE | BLOCK | 14 | 15 | 14 | 13 |
| R02 OPP_REQUIRED_FIELDS | BLOCK | 15 | 16 | 14 | 13 |
| R03 OPP_ACCOUNT_EXISTS | BLOCK | 20 | 22 | 17 | 14 |
| R04 OPP_OWNER_MISSING | WARN | 64 | 74 | 70 | 65 |
| R05 OPP_OWNER_ACTIVE | WARN | 8 | 35 | 28 | 20 |
| R06 OPP_STAGE_PICKLIST | BLOCK | 21 | 19 | 16 | 14 |
| R07 OPP_PROBABILITY_MATCHES_STAGE | WARN | 134 | 131 | 132 | 133 |
| R08 OPP_CLOSED_FLAGS_CONSISTENT | WARN | 35 | 37 | 33 | 35 |
| R09 OPP_FORECAST_CATEGORY_CONSISTENT | WARN | 51 | 55 | 61 | 61 |
| R10 OPP_AMOUNT_VALID | BLOCK | 87 | 85 | 93 | 89 |
| R11 OPP_AMOUNT_OUTLIER | WARN | 16 | 15 | 15 | 17 |
| R12 OPP_OPEN_CLOSEDATE_PAST | WARN | 27 | 23 | 28 | 23 |
| R13 OPP_CLOSEDATE_BEFORE_CREATED | WARN | 17 | 17 | 19 | 15 |
| R14 OPP_STALE_NO_ACTIVITY | WARN | 9 | 8 | 9 | 10 |
| R15 OPP_ON_INACTIVE_ACCOUNT | WARN | 16 | 14 | 12 | 10 |
| R16 ACC_DUPLICATE_NAME | WARN | 42 | 38 | 32 | 28 |
| R17 ACC_REQUIRED_FIELDS | WARN | 8 | 8 | 6 | 10 |
| R18 ACC_OWNER_ACTIVE | WARN | 32 | 71 | 71 | 71 |
| R19 PUR_OPP_EXISTS | BLOCK | 6 | 5 | 5 | 4 |
| R20 PUR_ACTIVE_ON_CLOSED_LOST | WARN | 40 | 41 | 38 | 36 |
| R21 PUR_SUBMITTED_DATE_CONSISTENT | WARN | 4 | 6 | 6 | 6 |
| R22 HIST_STAGE_ORDER | WARN | 55 | 55 | 52 | 52 |
| R23 HIST_OPP_EXISTS | BLOCK | 40 | 41 | 41 | 41 |
| R24 QUOTA_ROW_VALID | WARN | 3 | 3 | 3 | 0 |
| R25 OPP_LEAD_SOURCE_VALID | WARN | 49 | 49 | 55 | 49 |
| **BLOCK total** | | **203** | **203** | **200** | **188** |
| **WARN total** | | **610** | **680** | **670** | **641** |
| Rules with 0 exceptions | | 0 | 0 | 0 | 1 (R24) |

Standardisation fixed 64, 66, 71 and 75 stage-name case/whitespace variants in the four drops.

Week-to-week behaviour follows the planted scenarios:
- R05 jumps from 8 to 35 and R18 from 32 to 71 after an APAC rep leaves between drops 1 and 2.
- R05 falls to 20 in week 4, when half of the departed NA rep's open deals are reassigned.
- R24 goes to 0 when Finance removes the unknown-owner quota rows in week 4.

## Reconciliation

| Snapshot | Bridge (difference) | Quota tie-out | Row counts |
|---|---|---|---|
| 2026-11-23 | N/A (first drop) | WARN: 1.36% of closed won ($1,285,700) has no quota row; control total ties (diff 0.00) with $450,000 of unknown-owner quota excluded | PASS 5/5 |
| 2026-11-30 | PASS ($0.00) | WARN: 1.41% ($1,346,900) | PASS 5/5 |
| 2026-12-07 | PASS ($0.00) | WARN: 1.59% ($1,490,000) | PASS 5/5 |
| 2026-12-14 | PASS ($0.00) | WARN: 2.13% ($2,074,300), 18 owner-months; control total ties (diff 0.00) | PASS 5/5 |

Latest bridge (2026-12-07 to 2026-12-14):

| Line | Amount | Deals |
|---|---|---|
| Opening | $46,291,000 | 900 |
| New | +$4,916,400 | 102 |
| Closed Won | -$1,668,600 | 28 |
| Closed Lost | -$3,482,100 | 69 |
| Amount changes | +$38,400 | 48 |
| Released from quarantine | +$11,800 | 1 |
| Moved to quarantine | -$64,700 | 2 |
| Expected | $46,042,200 | |
| Actual | $46,042,200 | 904 |
| Difference | $0.00 | |
| Memo: slipped | $2,608,600 | 62 |
| Memo: pulled in | $239,200 | 4 |

Row counts on 2026-12-14:
- Opportunity: 10,013 raw = 9,870 model + 13 duplicates + 130 quarantined (1.30%)
- OpportunityHistory: 41,993 = 41,381 + 41 orphan rows + 571 rows of quarantined opportunities
- Pursuit__c: 1,190 = 1,186 + 4
- Quota: 1,052 = 1,052
- Account: 1,500 = 1,500

Overall reconciliation status is WARN in all four runs. The quota WARN comes from a quota row that was
deliberately removed from the file.

## KPIs: latest week (snapshot 2026-12-14)

| KPI | Value |
|---|---|
| Open pipeline | $46,042,200 (904 deals) |
| Weighted pipeline | $17,896,440 |
| Win rate (trailing 12 months, by count) | 22.2% (by amount: 18.4%) |
| Average deal size (won, 12 months) | $51,448 |
| Average sales cycle (won, 12 months) | 106.2 days |
| Coverage, Dec 2026 to Feb 2027 | 2.55x vs 3.0x target |
| Coverage by region | NA 2.66x, EMEA 2.09x, APAC 2.41x, LATAM 3.40x |
| Attainment Q4 2026 QTD | 85.6% ($12,991,400 of $15,182,000) |
| Attainment by region | APAC 135.7%, NA 78.7%, LATAM 78.6%, EMEA 55.6% |
| Attainment YTD | 89.5% |
| Forecast, as % of quarter quota | commit 93.6%, best case 117.2% |
| New pipeline (last 7 days) | $4,916,400 (102 deals) |
| Slipped deals (last 7 days) | 41 ($1,821,100) |
| Stale open deals (> 60 days no activity) | 10 ($394,000) |
| Pursuit win rate (bid pursuits) | 40.6%, vs 13.1% for similar-size deals without a pursuit |

KPI trend across the four snapshots:

| Snapshot | Open pipeline | Coverage | Attainment QTD |
|---|---|---|---|
| 2026-11-23 | $49.5M | 2.44x | 62.2% |
| 2026-11-30 | $48.8M | 2.45x | 68.5% |
| 2026-12-07 | $46.3M | 2.40x | 74.6% |
| 2026-12-14 | $46.0M | 2.55x | 85.6% |

### Generated insights for 2026-12-14

1. Open pipeline fell 0.5% week over week to $46.0M: $4.9M new, $1.7M won and $3.5M lost.
2. Pipeline coverage in EMEA is 2.1x of remaining quota for Dec 2026-Feb 2027 (target 3x); 3 of 4 regions
   are below target.
3. 2026Q4 closed won is $13.0M, 86% of the quarter's quota; commit forecast reaches 94% and best case 117%.
   APAC leads at 136%, EMEA trails at 56%.
4. Win rate over the last 13 weeks is 22% vs 22% in the prior 13 weeks (-0.4 pts); trailing-12-month win
   rate is 22%.
5. 10 open deals worth $394K have had no activity for more than 60 days and should be reviewed or closed
   out.
6. 41 deals ($1.8M) pushed their close date out this week; the largest share sits with Clara Park ($242K).
7. Validation raised 188 blocking and 641 warning exceptions; the most frequent warning is
   OPP_PROBABILITY_MATCHES_STAGE (133 records).

The 2026-12-07 run also produced an anomaly insight: new pipeline in the week of 30 Nov was $3.1M,
z = -3.5 against the trailing 12-week pattern.

## Automation

- **Manual steps replaced:** 12, listed in `docs/automation_before_after.md`. They cover export, cleaning,
  checks, the exception list, the bridge, the quota check, pivots, KPIs, commentary, the PDF, the e-mail
  and the dashboard update. The manual effort of about 5.5 hours per week is an **estimate**, not a
  measurement.
- **Measured durations:**

  | Run | Duration |
  |---|---|
  | Generate 4 drops | 13.8 s |
  | `run --all` | 44.9 s wall clock |
  | Per snapshot (`duration_seconds`) | 9.67 s, 10.91 s, 10.63 s, 11.25 s |
  | `run --snapshot latest` | 19.5 s (also rebuilds the prior week for the bridge, plus Tableau and site files) |
  | `scripts/run_weekly.ps1` | 46 s (refresh, 42 tests, screenshots) |

- **Outputs per run:**
  - Excel report (9 sheets)
  - exceptions xlsx (4 sheets) and csv
  - validation summary
  - 5 reconciliation files
  - 13 metrics files
  - insights markdown
  - model and tidy extracts
  - a distribution folder with 6 files: report, exceptions xlsx and csv, 2-page PDF, `.eml` draft with 3
    attachments, `.txt` draft
  - an upsert to `kpi_history.csv` and an append to `run_history.csv`

  The latest snapshot also produces `tableau/tableau_pipeline.csv` (10,922 rows: 9,870 opportunities +
  1,052 quota rows), `tableau/tableau_stage_history.csv` (41,381 rows) and `site/index.html`.
- **Scheduling:** `scripts/schedule_weekly_task.ps1` was created but not run, as instructed.
  `scripts/run_weekly.ps1` was executed successfully (exit 0).

## Tests

- **42 tests, all passing:** `python -m pytest -q` reports `42 passed`.
- Coverage of the suite:
  - All 25 rules pass on a clean dataset and catch their planted issue (26 tests).
  - The rule catalogue is complete.
  - BLOCK rules drive quarantine.
  - Metric math: win rate, weighted pipeline, coverage, attainment, stage conversion, KPIs on a hand-built
    model.
  - The bridge ties out for 3 week pairs and FAILs on a duplicated model row.
  - Row counts and the quota control total tie.
  - An idempotent re-run gives identical CSV outputs, upserts the KPI history and produces the full
    package.

## What could not be done, and why

1. **GitHub Actions workflow not pushed, so no workflow run and no live Pages site.**
   - GitHub rejects pushes that add `.github/workflows/*` from an OAuth token without the `workflow`
     scope. The local gh and Git Credential Manager tokens only have `gist, read:org, repo`.
   - Adding the scope needs an interactive browser approval. An SSH push was not permitted in this
     session.
   - The workflow is committed locally on `main` as the next commit, along with a README update. To
     finish:

     ```
     gh auth refresh -h github.com -s workflow
     git push origin main
     ```

     The push triggers the workflow, which runs the pipeline and tests and deploys Pages. Nothing else
     is needed: Pages is already set to GitHub Actions.
   - Before publishing, local history was rebuilt so the workflow file was not in any pushed commit.
     The code is identical apart from that file.
2. **No real Excel PivotTables or Power Query.** Excel is not installed. See the Excel COM section above.
3. **Tableau Public dashboard not published.** It needs a Tableau Public account sign-in, which this
   build was not allowed to create. The data files and the step-by-step guide are ready. The README holds
   a placeholder link.

## Facts for resume (verified on this build)

1. Built an automated weekly sales-pipeline reporting pipeline in Python, pandas and DuckDB SQL. It
   processes 6 Salesforce-style objects (about 55,800 rows per weekly export) in about 11 seconds per
   snapshot.
2. Wrote 25 SQL data-validation rules (7 blocking, 18 warning) covering completeness, uniqueness,
   referential integrity, picklists, stage-probability logic and stale deals. They surfaced 813 to 883
   exceptions per weekly drop.
3. Automated exception routing: every exception carries its owner, region, account, issue detail and
   recommended action, with summaries by owner and by rule in Excel.
4. Designed a week-over-week pipeline bridge with 8 movement categories that tied to $0.00 across 3
   consecutive weekly snapshots ($46.3M to $46.0M in the latest week).
5. Reconciled closed-won bookings against the Finance quota file by owner-month, with a control total.
   It flagged 1.4% to 2.1% of bookings with no quota row. Row counts tie raw to model for 5 of 5 objects.
6. Quarantined unusable CRM records (130 opportunities, 1.3%, plus 13 duplicate rows in the latest week)
   so pipeline KPIs exclude bad data.
7. Calculated pipeline KPIs:
   - open and weighted pipeline: $46.0M and $17.9M
   - win rate: 22.2%
   - coverage: 2.55x vs a 3x target
   - Q4 attainment: 85.6%
   - sales cycle: 106 days
   - also stage conversion, ageing, forecast commit and best case, slippage and pursuit win rate (40.6%)
8. Generated 7 rule-based, plain-English insights per week, and flagged week-over-week anomalies above 2
   standard deviations (for example, a z = -3.5 drop in new pipeline).
9. Produced a 9-sheet Excel report: Excel Tables, an XLOOKUP owner lookup, SUMIFS and COUNTIFS pivot grids,
   data validation and conditional formatting. Also wrote Power Query M code and Excel COM automation for
   live PivotTables.
10. Built an interactive Plotly dashboard with a region filter and dark mode: KPI tiles, stage, funnel,
    win-rate trend, attainment, ageing heatmap and exceptions. Built a GitHub Actions workflow to refresh
    and deploy it weekly to GitHub Pages; its first deployment is pending the `workflow` token scope.
11. Prepared a Tableau-ready extract of 10,922 rows that combines opportunity and quota grain so quota
    sums correctly, plus 41,381 stage-history rows, and wrote a click-by-click Tableau Public build guide.
12. Automated weekly distribution: a 2-page PDF executive summary and a ready-to-send `.eml` draft with
    3 attachments. Covered the pipeline with 42 passing pytest tests, including an idempotent re-run test.
