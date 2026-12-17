# Tableau Public build guide (web authoring, no desktop install)

This guide builds the **Northwind Sales Pipeline** dashboard in the browser with Tableau Public's
free web authoring, using the two extracts the pipeline writes:

| File | Grain | Rows (snapshot 2026-12-14) |
|---|---|---|
| `tableau/tableau_pipeline.csv` | one row per opportunity (`record_type = Opportunity`) **plus** one row per owner-month quota (`record_type = Quota`) | 9,870 opportunities + 1,052 quota rows |
| `tableau/tableau_stage_history.csv` | one row per stage/amount/close-date change (OpportunityHistory) | 41,381 |

Why quota rows sit in the same file: quota is at owner-month grain, while opportunities are at deal grain.
If quota were only repeated on every deal (`owner_month_quota`), summing it would double count.
Separate `Quota` rows mean `SUM([Quota Amount])` is always correct, and the Region / Owner / Quarter
filters apply to both deals and quota. Quota rows leave every opportunity field empty, so they never
change deal counts or amounts.

> Tableau Public renames columns on import (`close_date` becomes **Close Date**, `quota_amount` becomes
> **Quota Amount**). The formulas below use the renamed field names. Menu names and button positions may
> vary slightly between Tableau Public releases. Look for the closest equivalent if a label differs.

---

## 1. Sign in and open web authoring

1. Go to **https://public.tableau.com** and click **Sign In** (or **Sign Up** for a free profile).
2. In the top bar, click **Create** and choose **Web Authoring**. A new browser tab opens with the
   *Connect to Data* dialog.
3. In *Connect to Data*, choose **Files**, then drag `tableau/tableau_pipeline.csv` from your clone onto the
   upload area (or click **Upload from computer**).
4. On the Data Source page, check the field types in the preview grid. Click the type icon above a column to
   change it:
   - **Date**: Snapshot Date, Created Date, Close Date, Close Month, Stage Entered Date, Last Activity Date
   - **Number (whole)**: Stage Order, Probability, Days In Stage, Cycle Days, Age Days, Is Open, Is Closed, Is Won
   - **Number (decimal)**: Amount, Weighted Amount, Owner Month Quota, Quota Amount
   - **String**: everything else
5. Add the second file. Click **Data > New Data Source > Files** (in web authoring: the **Add** link next to
   *Connections*) and upload `tableau/tableau_stage_history.csv`. Keep it as a separate data source. Do not
   join it to the pipeline file.
6. Click **Sheet 1** at the bottom-left to start building.

## 2. Calculated fields

Make sure the **tableau_pipeline** data source is selected in the Data pane. For each field below, click the
drop-down arrow at the top of the Data pane, choose **Create Calculated Field...**, paste the name and
formula, and click **OK**.

| Name | Formula |
|---|---|
| `Open Pipeline` | `SUM(IF [Status] = "Open" THEN [Amount] END)` |
| `Weighted Pipeline` | `SUM(IF [Status] = "Open" THEN [Amount] * [Probability] / 100 END)` |
| `Closed Won` | `SUM(IF [Status] = "Won" THEN [Amount] END)` |
| `Quota` | `SUM([Quota Amount])` |
| `Win Rate` | `SUM([Is Won]) / SUM([Is Closed])` |
| `Attainment %` | `[Closed Won] / [Quota]` |
| `In Coverage Horizon` | `[Close Month] >= DATETRUNC('month', [Snapshot Date]) AND [Close Month] < DATEADD('month', 3, DATETRUNC('month', [Snapshot Date]))` |
| `Coverage` | `SUM(IF [In Coverage Horizon] AND [Status] = "Open" THEN [Amount] END) / ( SUM(IF [In Coverage Horizon] THEN [Quota Amount] END) - SUM(IF [In Coverage Horizon] AND [Status] = "Won" AND [Close Date] < [Snapshot Date] THEN [Amount] END) )` |
| `Stage Age Bucket` | `IF [Days In Stage] <= 15 THEN "0-15" ELSEIF [Days In Stage] <= 30 THEN "16-30" ELSEIF [Days In Stage] <= 60 THEN "31-60" ELSEIF [Days In Stage] <= 90 THEN "61-90" ELSE "90+" END` |
| `Coverage Target` | `3` |

Formats. Right-click a field, choose **Default Properties > Number Format**, then:
- Open Pipeline, Weighted Pipeline, Closed Won, Quota: **Currency (Custom)**, 1 decimal, display units **Millions (M)**
- Win Rate, Attainment %: **Percentage**, 1 decimal
- Coverage: **Number (Custom)**, 1 decimal, suffix `x`

These match the pipeline's own definitions in [docs/business_rules.md](docs/business_rules.md). The
Coverage figure for the latest snapshot should come out close to the dashboard's 2.6x.

## 3. Worksheets

Rename each sheet by double-clicking its tab at the bottom.

### (1) Pipeline by Stage (bar)
1. Drag **Stage** to *Columns* and **Open Pipeline** to *Rows*.
2. Drag **Status** to *Filters* and tick **Open** only. This removes empty stages and the quota rows.
3. Sort stages in funnel order: right-click **Stage** on *Columns* > **Sort...** > *Sort By* **Field**,
   choose **Stage Order**, aggregation **Minimum**, **Ascending**.
4. Drag **Stage Order** to *Color* and pick the sequential **Blue** palette.
5. Drag **Open Pipeline** to *Label*. Name the sheet `Pipeline by Stage`.

### (2) Stage Conversion Funnel
1. Switch the data source (top of the Data pane) to **tableau_stage_history**.
2. Drag **Stage** to *Rows* and **Opportunity Id** to *Columns*, then right-click it and choose
   **Measure > Count (Distinct)**.
3. Drag **Stage** to *Filters* and untick **Closed Lost**.
4. Sort **Stage** by field **Stage Order** (Minimum), ascending, so Prospecting is at the top.
5. Optional centred funnel: create `Negative Count` = `-COUNTD([Opportunity Id])`. Put it on *Columns*
   left of the distinct count to get a mirrored bar, and hide that axis header.
6. Add a stage-to-stage conversion label with the quick table calculation
   `COUNTD([Opportunity Id]) / LOOKUP(COUNTD([Opportunity Id]), -1)`: create it as `Conversion vs Prior Stage`,
   format it as a percentage and drag it to *Label*. Name the sheet `Stage Funnel`.

### (3) Win Rate Trend (line)
1. Data source **tableau_pipeline**. Drag **Close Date** to *Columns*, right-click it and choose
   **Month (continuous, e.g. May 2015)**.
2. Drag **Win Rate** to *Rows* and **Region** to *Color*.
3. Drag **Is Closed** to *Filters*, choose **Sum** then **at least 1**. Alternatively drag **Status** and tick
   **Won** and **Lost**.
4. Drag **Close Date** to *Filters* > **Range of dates** and start at 2025-01-01. Exclude the current
   partial month.
5. Name the sheet `Win Rate Trend`.

### (4) Stage Ageing Heatmap
1. Drag **Stage Age Bucket** to *Columns* and **Stage** to *Rows*. Sort Stage by **Stage Order**.
2. Filter **Status** = **Open**.
3. In the *Marks* card, change the mark type to **Square**.
4. Drag **Opportunity Id** to *Color*, choose **Measure > Count (Distinct)**, and set the palette to
   sequential Blue. Drag the same field to *Label*.
5. Sort **Stage Age Bucket** manually as 0-15, 16-30, 31-60, 61-90, 90+ (drag the headers, or use **Sort >
   Manual**). Name the sheet `Stage Ageing`.

### (5) Quota Attainment vs Target (bullet)
1. Drag **Region** to *Rows*. Hold **Ctrl** and select **Closed Won** and **Quota** in the Data pane, then
   open **Show Me** (top right) and choose **Bullet Graph**.
2. If the bar shows Quota and the reference line shows Closed Won, right-click the axis and choose
   **Swap Reference Line Fields**.
3. Drag **Close Quarter** to *Filters* and choose the current quarter (`2026-Q4` for the sample data).
4. Drag **Attainment %** to *Label*. Name the sheet `Attainment vs Quota`.
   *(Alternative: a side-by-side bar with Measure Names on Color, using Closed Won and Quota.)*

### (6) Top 10 Open Deals (table)
1. Drag **Opportunity Name**, **Account Name**, **Owner Name**, **Stage** and **Close Date** (as an exact date:
   right-click > **Exact Date**) to *Rows*.
2. Drag **Amount** to *Text* (Sum) and filter **Status** = **Open**.
3. Right-click **Opportunity Name** on *Rows* > **Filter...** > **Top** tab > **By field: Top 10 by Amount
   (Sum)**.
4. Sort descending by Amount: click the sort icon on the Amount header. Name the sheet `Top 10 Open Deals`.

### KPI tiles (optional, recommended)
Create four small sheets, each with a single measure on *Text*: **Open Pipeline**, **Weighted Pipeline**,
**Coverage**, and **Win Rate** (the Win Rate tile needs a **Status** filter of Won and Lost). Increase the
font to 20+ pt (Marks > *Text* > **...**).

## 4. Filters (Region, Owner, Quarter)

On the `Pipeline by Stage` sheet:
1. Drag **Region**, **Owner Name** and **Close Quarter** to *Filters* and keep all values selected.
2. For each one, right-click the pill on the *Filters* shelf > **Apply to Worksheets > All Using This Data
   Source**.
3. Right-click each one > **Show Filter**. On the dashboard, set Region to **Single Value (dropdown)** or
   **Multiple Values (dropdown)**.

The Region, Owner and Quarter filters then drive every pipeline-file sheet, including the quota rows, so
attainment and coverage stay correct for the selected region. To have them drive the funnel too, add the
same filters to the stage-history sheet. That file carries Region and Owner Name.

## 5. Dashboard layout

1. Click the **New Dashboard** icon at the bottom. Under *Size*, choose **Automatic**, or **Fixed 1400 x
   1000** for a stable embed.
2. Tick **Show dashboard title** and rename the title to
   `Northwind Advisory - Weekly Sales Pipeline (synthetic data)`.
3. Layout, from top to bottom:
   - **Row 1**: the four KPI tiles in a *Horizontal* container.
   - **Row 2**: `Pipeline by Stage` (left) and `Stage Funnel` (right).
   - **Row 3**: `Win Rate Trend` (left) and `Attainment vs Quota` (right).
   - **Row 4**: `Stage Ageing` (left) and `Top 10 Open Deals` (right).
   - **Right rail or top bar**: the Region, Owner and Quarter filters.
4. Select `Pipeline by Stage` and click the funnel icon (**Use as Filter**). Clicking a stage then filters the
   Top 10 table.
5. Add a *Text* object with: "Source: Salesforce-style CRM exports (synthetic). Refreshed weekly by a Python
   + DuckDB pipeline. Definitions: github.com/Sinchana-gowda10/sales-pipeline-analytics".

## 6. Publish and copy the link

1. Click **File > Save to Tableau Public As...** (or the **Publish As** button) and name the workbook
   `Northwind Sales Pipeline Analytics`.
2. When it opens on your profile, click **Share** (the share icon under the viz) > **Copy Link**.
3. Paste the link into `README.md` under **Tableau dashboard**, replacing the placeholder.
4. Optional: in the viz's **Settings**, turn on **Allow access** so people can download the workbook.

## 7. Weekly refresh

Tableau Public web authoring has no scheduled refresh for uploaded CSVs. Each Monday, after the pipeline
runs, open the workbook in web authoring, use **Data > Replace Data Source** (or **Edit Connection**) to
upload the new `tableau_pipeline.csv`, and save. The column layout is stable from week to week, so every
sheet keeps working.
