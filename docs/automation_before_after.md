# Automation: before and after

## Manual process replaced

These are the steps a Sales Analytics & Insights associate would typically do by hand each Monday for a
pipeline pack. The manual minutes are **estimates**, included only to show scale. They were not timed.
The automated timings in the next section were **measured** on this project.

| # | Manual step | Estimated manual effort | Automated by |
|---|---|---|---|
| 1 | Export six Salesforce objects / reports, save to a dated folder | 15 min | Scheduled export drop into `data/raw/<date>/` (simulated by `pipeline generate`) |
| 2 | Open the CSVs in Excel, fix types, trim text, fix stage spellings | 20 min | `ingest.standardise()` (75 stage values standardised in the 2026-12-14 drop) |
| 3 | Eyeball the data for problems (duplicates, missing owners, past close dates...) | 45 min | 25 SQL rules in DuckDB (829 exceptions found and routed in the 2026-12-14 drop) |
| 4 | Build the exception list per owner and e-mail it | 30 min | `exceptions_<date>.xlsx` with owner, region, issue, action, e-mail placeholder, summaries by rule and owner |
| 5 | Reconcile this week's pipeline with last week's and explain the movement | 40 min | Pipeline bridge. Ties to 0.00 on all three week-over-week comparisons |
| 6 | Check bookings against the Finance quota file | 20 min | Quota tie-out with control total and unmatched owner-months |
| 7 | Refresh pivots for stage x region, win rate by owner, attainment by month | 30 min | Excel report (formula pivots, or live PivotTables and Power Query when Excel is present) |
| 8 | Calculate KPIs (coverage, win rate, cycle, conversion, ageing, forecast) | 40 min | `metrics.compute()` |
| 9 | Write the commentary | 30 min | 5 to 7 rule-based insights |
| 10 | Build the PDF summary and charts | 30 min | `distribution.build_pdf()` (2 pages) |
| 11 | Draft the e-mail to leadership with attachments | 10 min | `.eml` draft (opens unsent in Outlook) and `.txt` |
| 12 | Update the Tableau source and the web dashboard | 20 min | `tableau/*.csv` regenerated, GitHub Pages redeployed by Actions |
| | **Total (estimate)** | **about 5.5 hours per week** | **about 20 seconds of compute, plus human review** |

## Measured run times

Measured on the development laptop (Windows 11, Python 3.12, no Excel installed) on 2026-12-17 with
PowerShell `Measure-Command` and the pipeline's own `duration_seconds` in `outputs/run_history.csv`.

| Run | Measured duration |
|---|---|
| Generate 4 weekly drops (about 55k rows each) | 13.8 s |
| `python -m pipeline run --all` (4 snapshots) | 44.9 s wall clock |
| Per snapshot (`duration_seconds`): 2026-11-23 / 11-30 / 12-07 / 12-14 | 9.67 s / 10.91 s / 10.63 s / 11.25 s |
| `python -m pipeline run --snapshot latest` (also rebuilds the prior week for the bridge, plus Tableau files and the site) | 19.5 s wall clock |
| `scripts/run_weekly.ps1` (refresh + 42 tests + Playwright screenshots) | 46 s |

GitHub Actions run times are recorded in `REPORT.md`.

## Outputs produced per run

For each snapshot `<date>`:

- `outputs/reports/Sales_Pipeline_Report_<date>.xlsx` (9 sheets)
- `outputs/exceptions/exceptions_<date>.xlsx` and `.csv`
- `outputs/validation/validation_summary_<date>.csv`
- `outputs/reconciliation/` (5 files): bridge, bridge detail, quota tie-out, row counts, JSON
- `outputs/metrics/<date>/` (13 files: KPIs JSON plus 12 breakdown and series tables)
- `outputs/insights/insights_<date>.md`
- `outputs/model/<date>/fact_opportunity.csv` and `quota_owner_month.csv`
- `outputs/tidy/pipeline_tidy_<date>.csv`, the Power Query source
- `outputs/distribution/<date>/` (6 files): Excel report, exceptions xlsx and csv, PDF summary, `.eml`
  and `.txt` e-mail drafts
- An upserted row in `outputs/kpi_history.csv` and an appended row in `outputs/run_history.csv`

For the latest snapshot only:

- `tableau/tableau_pipeline.csv`, `tableau/tableau_stage_history.csv`
- `site/index.html`, the dashboard deployed to GitHub Pages
