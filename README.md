# Sales Pipeline Analytics & Automated Reporting

Weekly sales-operations reporting, automated end to end. The pipeline takes Salesforce-style CRM exports
(accounts, users, opportunities, stage history, pursuits and Finance quotas) for a fictional consulting
firm, **Northwind Advisory**. It then:

- validates and reconciles the data
- quarantines bad records and routes exceptions to their owners
- calculates pipeline KPIs and writes plain-English insights
- publishes an Excel report, Tableau-ready extracts, a PDF executive summary, an e-mail draft and an
  interactive web dashboard

The whole refresh runs with one command, or every Monday on GitHub Actions.

**Live dashboard:** https://sinchana-gowda10.github.io/sales-pipeline-analytics/ _(Pages is enabled with source = GitHub Actions; the site goes live on the first run of the weekly-refresh workflow, see REPORT.md)_
**Tableau Public dashboard:** _link to be added after publishing. See [TABLEAU_GUIDE.md](TABLEAU_GUIDE.md)._
**Sample outputs:** [samples/](samples/) (Excel report, PDF summary, exceptions file, e-mail draft)

![Dashboard](docs/images/dashboard_top.png)

> **Honest note:** all data is synthetic, produced by a seeded generator. Field names follow the real
> Salesforce schema (`StageName`, `ForecastCategoryName`, `OpportunityHistory`, a custom `Pursuit__c`
> object...), but there is no real company or customer data and no Salesforce connection.

---

## What it does

| Step | What happens | Result (latest drop, 2026-12-14) |
|---|---|---|
| Ingest | Reads the weekly export drop `data/raw/<date>/*.csv` (6 objects) | 55,793 rows |
| Standardise | Casts types, trims text, turns blanks into nulls, maps stage spelling variants | 75 stage values fixed |
| Validate | 25 named SQL rules in DuckDB (`sql/validation/*.sql`), severity BLOCK or WARN | 829 exceptions (188 BLOCK, 641 WARN) |
| Reconcile | (a) week-over-week pipeline bridge, (b) closed won vs Finance quota, (c) row counts raw to model | Bridge difference **$0.00**; quota WARN (2.13% unmatched); rows tie for 5/5 objects |
| Model | Opportunity-grain fact table built in SQL, with BLOCK records quarantined | 9,870 clean opportunities |
| Metrics | Pipeline, weighted pipeline, win rate, cycle, conversion, ageing, coverage, attainment, forecast, slippage, pursuits, anomaly flags | see KPIs below |
| Insights | 5 to 7 rule-based sentences (no LLM) | e.g. *"Pipeline coverage in EMEA is 2.1x of remaining quota for Dec 2026-Feb 2027 (target 3x)"* |
| Publish | Excel report, exceptions file, PDF, `.eml` draft, Tableau CSVs, GitHub Pages dashboard, run log | 6 files in the distribution package per run |

## Architecture

```mermaid
flowchart LR
    subgraph Sources["Weekly export drop (data/raw/YYYY-MM-DD)"]
        A[Account.csv]:::src
        U[User.csv]:::src
        O[Opportunity.csv]:::src
        H[OpportunityHistory.csv]:::src
        P[Pursuit__c.csv]:::src
        Q[Quota.csv<br/>Finance]:::src
    end
    Sources --> I[Ingest &amp;<br/>standardise<br/>pandas]
    I --> V[Validate<br/>25 SQL rules<br/>DuckDB]
    V -->|BLOCK = quarantine| M[Reporting model<br/>sql/model]
    V -->|exceptions| X[Exception report<br/>by owner &amp; rule]
    M --> R[Reconcile<br/>bridge / quota / rows]
    M --> K[Metrics &amp;<br/>anomaly flags]
    K --> N[Rule-based<br/>insights]
    K --> XL[Excel report<br/>Tables, pivots,<br/>XLOOKUP, Power Query]
    M --> T[Tableau extracts]
    K --> S[Plotly dashboard<br/>GitHub Pages]
    N --> D[Distribution package<br/>PDF + .eml draft]
    XL --> D
    X --> D
    R --> L[(run_history.csv)]
    classDef src fill:#eef4fc,stroke:#84b9f3
```

## How the weekly automation works

- **GitHub Actions** ([`.github/workflows/weekly-refresh.yml`](.github/workflows/weekly-refresh.yml)) runs on
  every push, every Monday at 03:30 UTC, and on manual dispatch. Each run sets up Python, installs the
  pinned requirements, generates the drops, runs `python -m pipeline run --all --excel openpyxl` and then
  `pytest`. It uploads the distribution package as a workflow artifact and deploys `site/` to GitHub
  Pages through `upload-pages-artifact` and `deploy-pages`. **The workflow never commits to the repo.**
- **Locally on Windows**, [`scripts/run_weekly.ps1`](scripts/run_weekly.ps1) runs the refresh (using Excel
  COM for live PivotTables and Power Query when Excel is installed), the tests, and the dashboard
  screenshots. [`scripts/schedule_weekly_task.ps1`](scripts/schedule_weekly_task.ps1) registers a Task
  Scheduler job for Monday 09:00. It is provided but not registered by this project.
- **Fail-safe.** If any reconciliation FAILs, the CLI exits with code 1, so the Action fails and the last
  good dashboard stays live. See [docs/runbook.md](docs/runbook.md).

## KPIs (snapshot 2026-12-14)

| KPI | Value | Definition |
|---|---|---|
| Open pipeline | **$46.0M** (904 deals) | Sum of Amount, open stages |
| Weighted pipeline | **$17.9M** | Amount x stage probability |
| Win rate (trailing 12 months) | **22.2%** | Won / (won + lost), by count |
| Average deal size (won) | **$51.4K** | Trailing 12 months |
| Average sales cycle | **106 days** | Created to closed, won deals |
| Pipeline coverage (Dec 2026 to Feb 2027) | **2.55x** vs 3x target | Pipeline in horizon / remaining quota |
| Quota attainment Q4 2026 QTD | **85.6%** ($13.0M of $15.2M) | Closed won / quarter quota |
| Forecast commit / best case | **93.6% / 117.2%** of quarter quota | Won QTD + Commit (+ Best Case) |
| Pursuit win rate | **40.6%** vs 13.1% for similar-size deals without a pursuit | Bid pursuits on closed deals |
| Deals slipped this week | **41** ($1.8M) | Close date pushed out in the last 7 days |

Full formulas are in [docs/business_rules.md](docs/business_rules.md). Every field is described in
[docs/data_dictionary.md](docs/data_dictionary.md).

## Validation and reconciliation

- **25 rules** cover completeness, uniqueness, referential integrity, picklists, stage vs probability,
  closed flags, forecast category, close-date logic, amount validity and outliers, owner and account
  status, stale deals, pursuit consistency, stage-history order and quota-file validity.
- **BLOCK** rules (7) quarantine the record from reporting. **WARN** rules (18) keep it but route it to
  the owner with a recommended action.
- Planted issues behave like a real CRM: some appear in later weeks and some get fixed. For example,
  R24 (unknown quota owner) drops from 3 to 0 when Finance corrects its file in week 4. R05 (open deals
  on inactive owners) jumps from 8 to 35 when an APAC rep leaves between drops 1 and 2.

| Snapshot | BLOCK | WARN | Bridge | Quota tie-out | Row counts |
|---|---|---|---|---|---|
| 2026-11-23 | 203 | 610 | N/A (first drop) | WARN 1.36% unmatched | PASS 5/5 |
| 2026-11-30 | 203 | 680 | PASS, diff 0.00 | WARN 1.41% | PASS 5/5 |
| 2026-12-07 | 200 | 670 | PASS, diff 0.00 | WARN 1.59% | PASS 5/5 |
| 2026-12-14 | 188 | 641 | PASS, diff 0.00 | WARN 2.13% | PASS 5/5 |

Latest bridge: opening $46.29M, +$4.92M new, -$1.67M won, -$3.48M lost, +$0.04M amount changes,
+$0.01M released and -$0.06M moved to quarantine, giving a closing $46.04M. 62 deals ($2.6M) slipped
their close date. The movement is shown as a memo line, because slipped deals stay in the pipeline.

## Excel report

`outputs/reports/Sales_Pipeline_Report_<date>.xlsx` has these sheets: **README, Summary KPIs, Pivot_Pipeline,
Pivot_WinRate, Pivot_Attainment, Exceptions, Data, Quota, Definitions**. It includes:
- Excel Tables: `tblData`, `tblQuota`, `tblOwners`, `tblExceptions`, `tblRules`
- an owner lookup: a dropdown driving `XLOOKUP` formulas
- SUMIFS and COUNTIFS pivot grids
- data validation (owner picker, exception fix-status dropdown)
- conditional formatting (coverage below target, attainment colour scale, BLOCK rows)

**Excel automation status:** Microsoft Excel isn't installed on the build machine (no COM class
registered), so the reports in this repo were built with the **openpyxl fallback**. The COM path in
[`pipeline/excel_com.py`](pipeline/excel_com.py) runs automatically when Excel is present, but it has not
been run on this machine. It adds the Power Query query (`Workbook.Queries.Add`), loads it to a table,
creates real PivotTables plus a region slicer, and refreshes. The M code is in [powerquery/](powerquery/),
with manual loading steps.

## Tableau

`tableau/tableau_pipeline.csv` is a single opportunity-grain file plus owner-month quota rows, so quota
sums correctly. `tableau/tableau_stage_history.csv` holds the stage-change log.
[TABLEAU_GUIDE.md](TABLEAU_GUIDE.md) gives click-by-click steps for Tableau Public **web authoring**:
calculated fields, six worksheets, filters, layout and publishing.

**Tableau Public link:** _placeholder, to be added after publishing._

## Screenshots

| All regions (light) | EMEA filter | Dark mode |
|---|---|---|
| ![full](docs/images/dashboard_full.png) | ![emea](docs/images/dashboard_emea.png) | ![dark](docs/images/dashboard_full_dark.png) |

## Tech stack

Python 3.12, pandas, DuckDB (SQL validation and model), openpyxl (Excel), pywin32 (optional Excel COM),
Power Query M, Plotly.js (dashboard), matplotlib (PDF), pytest, Playwright (screenshots), GitHub Actions and
GitHub Pages, PowerShell and Windows Task Scheduler.

## How to run

```powershell
git clone https://github.com/Sinchana-gowda10/sales-pipeline-analytics.git
cd sales-pipeline-analytics
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
$env:PYTHONUTF8 = 1

.venv\Scripts\python -m pipeline generate                 # 4 weekly export drops in data/raw
.venv\Scripts\python -m pipeline run --snapshot latest    # or --snapshot 2026-11-30, or --all
.venv\Scripts\python -m pytest -q                         # 42 tests
.venv\Scripts\python scripts\screenshot_dashboard.py      # optional: needs `python -m playwright install chromium`
start site\index.html
```

On macOS or Linux, use `.venv/bin/python` instead of `.venv\Scripts\python`.

## Repository layout

```
pipeline/            generate, ingest, validate, model, reconcile, metrics, insights,
                     excel_report, excel_com, tableau, site, distribution, run, CLI
sql/validation/      R01..R25 rule files (metadata header + DuckDB SELECT)
sql/model/           fact_opportunity, stage_history, quota_owner_month
powerquery/          Power Query M queries + loading instructions
tableau/             Tableau-ready extracts (latest snapshot)
samples/             sample Excel report, PDF, exceptions, e-mail draft, run log
docs/                data dictionary, business rules, runbook, automation before/after, images
scripts/             run_weekly.ps1, schedule_weekly_task.ps1, screenshot_dashboard.py
tests/               pytest suite (rules, metrics, reconciliation, idempotency)
```

## Documentation

- [docs/data_dictionary.md](docs/data_dictionary.md): every raw, model and output field
- [docs/business_rules.md](docs/business_rules.md): KPI formulas, validation rules, reconciliation logic
- [docs/runbook.md](docs/runbook.md): what to do when the refresh fails, how to fix each exception type
- [docs/automation_before_after.md](docs/automation_before_after.md): manual steps replaced, measured run times
- [REPORT.md](REPORT.md): build report with verified facts

## License

MIT, Sinchana H M. See [LICENSE](LICENSE).
