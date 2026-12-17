# Runbook: weekly refresh

## Normal weekly cycle

| When | What | Where |
|---|---|---|
| Monday 03:30 UTC | GitHub Actions `Weekly pipeline refresh` runs the generator, then `python -m pipeline run --all --excel openpyxl` and `pytest`. It uploads the distribution package as an artifact and deploys the dashboard to Pages | Actions tab |
| Monday 09:00 local | Optional local run (`scripts/run_weekly.ps1`, scheduled with `scripts/schedule_weekly_task.ps1`). Builds the Excel report through Excel COM when Excel is installed | `outputs/` |
| Monday, after the run | Review `outputs/distribution/<date>/email_draft_<date>.eml`, adjust the commentary, send to `sales-leadership@northwind.example` | Outlook / mail client |
| Monday to Thursday | Record owners fix exceptions. Sales Ops tracks progress in the `fix_status` column of the report's Exceptions sheet | Salesforce |

In production, the Salesforce exports (Data Loader, a scheduled report export, or an API extract) land in
`data/raw/<YYYY-MM-DD>/` with the six file names in [data_dictionary.md](data_dictionary.md). In this
project, `python -m pipeline generate` stands in for that step.

## How to check a run

1. `outputs/run_history.csv`: the last row should show the expected snapshot, `rules_total = 25`, and a
   `reconciliation_status` of PASS or WARN.
2. `outputs/reconciliation/reconciliation_<date>.json`: the bridge difference must be `0.0`.
3. `outputs/distribution/<date>/` should hold 6 files: the Excel report, the exceptions xlsx and csv, the
   PDF, and the email `.eml` and `.txt`.
4. The dashboard's **Weekly snapshot history** table should show the new snapshot.

## When the refresh fails

| Symptom | Likely cause | Fix |
|---|---|---|
| `Export file missing from drop` | A file was not exported or was renamed | Re-export the missing object into the same folder with the exact name (e.g. `Pursuit__c.csv`) and re-run `python -m pipeline run --snapshot <date>` |
| `Snapshot <date> not found` | Wrong date, or the folder has no `Opportunity.csv` | Run `python -m pipeline list` and use one of the listed dates |
| Exit code 1, `Overall reconciliation status: FAIL` | A reconciliation breached a FAIL threshold | Open `reconciliation_<date>.json` and check the cases below |
| Bridge FAIL (difference not 0) | Duplicate rows reached the model, or an opportunity changed in a way no movement category covers | Check `pipeline_bridge_detail_<date>.csv`, find the Ids involved, and check R01. Do not publish until it ties |
| Quota FAIL | Finance file is missing whole owners or months (more than 5% of closed won unmatched), or the control total doesn't tie | Send `quota_tieout_<date>.csv` (rows marked `closed won without quota row`) to FP&A and ask for a corrected file, then re-run |
| Row counts FAIL | More than 5% of opportunities quarantined, usually a broken export (wrong filter, truncated file, encoding) | Compare raw row counts with last week's in `run_history.csv`, re-export, and re-run |
| GitHub Actions `pytest` step fails | A code change broke a rule or metric | Run `python -m pytest -q` locally, fix it, and push. Pages is not deployed when the job fails, so the last good dashboard stays live |
| Pages deploy step fails | Pages not enabled, or the environment is protected | Check that Settings > Pages > Source is set to *GitHub Actions*, then re-run the workflow (`gh workflow run weekly-refresh.yml`) |
| Excel report says `openpyxl (COM failed)` | Excel is installed but the automation errored (an open dialog, a licence prompt, Power Query disabled) | Close Excel, run `scripts/run_weekly.ps1` again. The openpyxl report is still complete; only the live pivots are missing |

Re-running is safe. Outputs for a snapshot are overwritten in place, `kpi_history.csv` is upserted by
snapshot, and only `run_history.csv` gains a new row. `test_idempotent_rerun` covers this.

## How to fix each exception type (in Salesforce)

| Rule | What the owner / Sales Ops does |
|---|---|
| R01 Duplicate Id | Nothing in Salesforce if it is an export duplicate (it is removed automatically). If two records really exist, merge them |
| R02 Required field missing | Open the opportunity and fill in the missing field (usually Close Date) |
| R03 Account not found | Re-parent the opportunity to the correct account, or fix the export filter if the account was excluded |
| R04 Owner missing | Assign an owner (territory rules or the regional manager) |
| R05 Owner inactive | Reassign open deals of leavers. Use Mass Transfer Records for volume |
| R06 Invalid stage | Set a valid stage. If the team uses an unofficial stage, raise it with RevOps for a process decision |
| R07 Probability mismatch | Reset to the stage default, or note the reason for an override in the Next Step field |
| R08 Flags inconsistent | Usually an integration or field-update issue. Raise it with the CRM admin. Reporting derives flags from the stage |
| R09 Forecast category mismatch | Align with the stage, or confirm the manual override with the manager |
| R10 Amount invalid | Enter the deal value. The deal is excluded from pipeline totals until fixed |
| R11 Amount outlier | Confirm with the owner. Correct keying errors (extra zeros) |
| R12 Close date in past | Update the close date (this is a slip) or close the deal as won or lost |
| R13 Close before created | Correct the close date |
| R14 Stale deal | Log the next step or close it out. Review in the weekly pipeline call |
| R15 Inactive account | Reactivate the account or close the opportunity |
| R16 Duplicate account name | Review and merge accounts (Account > Merge Accounts) |
| R17 Account fields missing | Complete Industry and Billing Country |
| R18 Account owner inactive | Reassign the account to an active rep |
| R19 Pursuit without opportunity | Re-link the pursuit, or delete it if it was created in error |
| R20 Active pursuit on lost deal | Pursuit lead sets Status to Lost and releases the bid team |
| R21 Submitted date inconsistent | Enter or clear Submitted_Date__c to match the status |
| R22 History out of order | CRM admin investigates back-dated updates or integration timestamps |
| R23 History for unknown opportunity | Check for deleted records or a mismatched export filter |
| R24 Quota row invalid | FP&A corrects the quota file (unknown owner, non-positive amount, duplicate) |
| R25 Lead source missing | Owner sets Lead Source so marketing attribution is complete |

Owner e-mail placeholders (`firstname.lastname@northwind.example`) are in the exceptions file. Use
**Summary by owner** to send each owner their list.
