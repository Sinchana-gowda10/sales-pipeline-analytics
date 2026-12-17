# Power Query (M) queries

These queries load the tidy CSV extracts written by `python -m pipeline run` into Excel.

| File | Query name | Loads |
|---|---|---|
| `SourceFolder.pq` | `SourceFolder` | Text parameter: folder containing `pipeline_tidy_latest.csv` (`outputs/tidy/`) |
| `PipelineTidy.pq` | `PipelineTidy` | Opportunity-grain table, typed and filtered, plus a stage-age bucket column |
| `Quota.pq` | `Quota` | Finance quota by owner-month |

## Load them manually (Excel 365 / 2021, Windows)

1. Open Excel > **Data** > **Get Data** > **From Other Sources** > **Blank Query**.
2. In the Power Query Editor, **Home** > **Advanced Editor**, paste the contents of `SourceFolder.pq`,
   click **Done**, and rename the query to `SourceFolder` (right pane, *Query Settings > Name*).
   Edit the path to match your clone if it is not `C:\Projects\sales-pipeline-analytics`.
3. Repeat for `PipelineTidy.pq` (name `PipelineTidy`) and `Quota.pq` (name `Quota`).
4. **Home** > **Close & Load To...** > **Table** > **New worksheet** for `PipelineTidy` and `Quota`
   (choose *Only Create Connection* for `SourceFolder`).
5. Insert PivotTables from the `PipelineTidy` table: **Insert** > **PivotTable** > *From Table/Range*.
   Suggested: Rows = `stage`, Columns = `region`, Values = Sum of `amount`, Filter `status` = Open.
6. Each Monday after the pipeline runs, **Data** > **Refresh All** picks up the new extract.

## Automated path

`pipeline/excel_com.py` performs the same steps through Excel COM automation (`Workbook.Queries.Add`,
a Mashup OLE DB connection loaded to a table, `PivotCaches().Create`, `SlicerCaches.Add2`) when Microsoft
Excel is installed. On machines without Excel (and in GitHub Actions) the report is built with openpyxl
instead and these `.pq` files are provided for manual loading.
