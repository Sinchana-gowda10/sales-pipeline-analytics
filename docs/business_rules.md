# Business rules: KPI definitions, validation and reconciliation

## KPI definitions

All KPIs are computed in `pipeline/metrics.py` from the clean reporting model. The snapshot date `S` is
the export drop date, and data covers activity up to `S - 1`.

| KPI | Formula | Notes |
|---|---|---|
| Open pipeline | `SUM(amount)` where `status = Open` | Open stages are Prospecting through Negotiation/Review |
| Weighted pipeline | `SUM(amount * stage_probability / 100)` for open deals | Uses the stage default probability (10/20/40/60/80), not the CRM-entered value, so R07 errors don't distort it |
| Pipeline by stage | Open pipeline grouped by stage | Also by region, owner, industry and lead source |
| Win rate | `won / (won + lost)` by count, deals closed in `[S - 365d, S)` | An amount-weighted variant is also reported |
| Average deal size | `AVG(amount)` of Closed Won, trailing 12 months | |
| Average sales cycle | `AVG(close_date - created_date)` in days, Closed Won, trailing 12 months | |
| Stage-to-stage conversion | `deals reaching stage n+1 / deals that reached stage n and have left it` | Cohort is deals created in the last 12 months. Deals still open in stage n are excluded from the denominator. Stage reach comes from OpportunityHistory |
| Stage ageing | `S - stage_entered_date` for open deals, bucketed 0-15 / 16-30 / 31-60 / 61-90 / 90+ days | |
| Pipeline coverage | `open pipeline with close_date in H / (quota for H - closed won in H to date)` | H is the current month plus the next 2 months. Target is **3.0x** |
| Quota attainment | `closed won / quota` for the same owner(s) and period | Reported QTD (quarter quota), YTD and monthly |
| Forecast (commit) | `closed won QTD + open Commit-category amount closing in the rest of the quarter` | Shown as % of quarter quota |
| Forecast (best case) | `commit + open Best Case-category amount closing in the quarter` | |
| New pipeline created | `SUM(amount)` of opportunities created in `[S - 7d, S)` | |
| Slipped deals | Open deals with an OpportunityHistory row in `[S - 7d, S)` whose `CloseDate` is later than the previous row's | Also shown as a memo line in the bridge (snapshot-to-snapshot) |
| Stale deals | Open deals with `S - LastActivityDate > 60` days | Same rule as R14 |
| Pursuit win rate | `won / (won + lost)` for `Pursuit__c` with `Bid_Decision__c = Bid` on closed opportunities | Compared with non-pursuit deals of similar size |
| Anomaly flag | Week-over-week change z-score `> 2` | The z-score is `(delta - mean) / std` of the previous 12 weekly deltas. Applied to new pipeline, closed-won bookings and weekly win rate over the last 52 weeks |

### Insights (rule-based, no LLM)

`pipeline/insights.py` turns the metrics into 5 to 7 plain-English sentences each week. They cover:
- pipeline movement from the bridge
- the region with the lowest coverage against the 3x target
- quarter attainment and forecast, plus the leading and trailing regions
- win rate over the last 13 weeks against the prior 13
- stale deals
- slipped deals and the owner with the most slipped value
- the latest-week anomaly, if any
- data-quality volume

## Validation rules

There are 25 rules in `sql/validation/R*.sql`. Each file carries its metadata as header comments
(`rule_id`, `name`, `object`, `severity`, `description`, `action`), followed by a DuckDB `SELECT` that
returns one row per failing record.

- **BLOCK**: the record can't be used reliably. It is quarantined from the reporting model (or, for R01,
  the duplicate row is dropped) and must be fixed in Salesforce.
- **WARN**: the record stays in reporting but is flagged to its owner with a recommended action.

| Rule | Name | Object | Severity | Check |
|---|---|---|---|---|
| R01 | OPP_ID_UNIQUE | Opportunity | BLOCK | Opportunity Id unique in the export (dup rows removed, latest `LastModifiedDate` kept) |
| R02 | OPP_REQUIRED_FIELDS | Opportunity | BLOCK | AccountId, Name, StageName, CloseDate, CreatedDate populated |
| R03 | OPP_ACCOUNT_EXISTS | Opportunity | BLOCK | AccountId exists in Account export |
| R04 | OPP_OWNER_MISSING | Opportunity | WARN | OwnerId populated |
| R05 | OPP_OWNER_ACTIVE | Opportunity | WARN | Open deal owner exists and is active |
| R06 | OPP_STAGE_PICKLIST | Opportunity | BLOCK | StageName is a valid picklist value (after case/whitespace standardisation) |
| R07 | OPP_PROBABILITY_MATCHES_STAGE | Opportunity | WARN | Probability = stage default |
| R08 | OPP_CLOSED_FLAGS_CONSISTENT | Opportunity | WARN | IsClosed/IsWon agree with StageName |
| R09 | OPP_FORECAST_CATEGORY_CONSISTENT | Opportunity | WARN | ForecastCategoryName matches stage mapping |
| R10 | OPP_AMOUNT_VALID | Opportunity | BLOCK | Amount populated and > 0 |
| R11 | OPP_AMOUNT_OUTLIER | Opportunity | WARN | Amount > 20x median deal |
| R12 | OPP_OPEN_CLOSEDATE_PAST | Opportunity | WARN | Open deal with CloseDate before snapshot |
| R13 | OPP_CLOSEDATE_BEFORE_CREATED | Opportunity | WARN | CloseDate earlier than CreatedDate |
| R14 | OPP_STALE_NO_ACTIVITY | Opportunity | WARN | Open deal with no activity > 60 days |
| R15 | OPP_ON_INACTIVE_ACCOUNT | Opportunity | WARN | Open deal on an inactive account |
| R16 | ACC_DUPLICATE_NAME | Account | WARN | Account name unique (case/whitespace-insensitive) |
| R17 | ACC_REQUIRED_FIELDS | Account | WARN | Name, Industry, BillingCountry populated |
| R18 | ACC_OWNER_ACTIVE | Account | WARN | Active account owned by an active user |
| R19 | PUR_OPP_EXISTS | Pursuit__c | BLOCK | Opportunity__c exists |
| R20 | PUR_ACTIVE_ON_CLOSED_LOST | Pursuit__c | WARN | No active pursuit on a Closed Lost opportunity |
| R21 | PUR_SUBMITTED_DATE_CONSISTENT | Pursuit__c | WARN | Submitted/Won have Submitted_Date__c; Not Started/In Progress do not |
| R22 | HIST_STAGE_ORDER | OpportunityHistory | WARN | Stage history moves forward in time |
| R23 | HIST_OPP_EXISTS | OpportunityHistory | BLOCK | History rows reference a known opportunity |
| R24 | QUOTA_ROW_VALID | Quota | WARN | Known owner, positive amount, unique owner-month |
| R25 | OPP_LEAD_SOURCE_VALID | Opportunity | WARN | LeadSource populated with a valid value |

Before the rules run, standardisation trims whitespace, turns blank strings into nulls, casts types, and
maps case or whitespace variants of stage names to the picklist. For example, `" closed lost "` and
`"CLOSED WON"` are fixed; 75 values were fixed in the 2026-12-14 drop. Genuinely invalid values are
left for R06.

## Reconciliation

| Check | Logic | PASS / WARN / FAIL |
|---|---|---|
| (a) Pipeline bridge | Every opportunity open in the prior or current snapshot is classified exactly once: New, Closed Won, Closed Lost, Amount change, Reopened, Released from quarantine, Moved to quarantine, Removed from export. `Opening + movements` must equal the closing open pipeline, which is computed independently from all current model rows. Slipped and pulled-in deals are memo lines, because they stay in the pipeline | PASS if the difference is within 0.01, otherwise FAIL. N/A for the first drop |
| (b) Closed Won vs Finance quota | Closed won by owner-month (quota months only) is matched to the quota file. The control total is `quota file - excluded rows (unknown owner or non-positive) = model quota` | WARN if more than 1% of closed won has no quota row or any quota row is excluded. FAIL if more than 5% has no quota row, or the control total does not tie |
| (c) Row counts raw vs model | `raw = model + duplicates removed + quarantined + excluded with parent`, per object | FAIL if it doesn't tie. For Opportunity: WARN if more than 3% is quarantined, FAIL if more than 5% |

The CLI exits with code 1 if any reconciliation is FAIL (unless `--allow-fail` is passed), which fails the
GitHub Actions run before deployment.
