// Query "PipelineTidy": loads the latest tidy opportunity extract produced by
// `python -m pipeline run`, sets data types, removes unusable rows and adds
// helper columns. Load To > Table (new worksheet) and build PivotTables from it.
let
    Source = Csv.Document(
        File.Contents(SourceFolder & "pipeline_tidy_latest.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(
        Promoted,
        {
            {"opportunity_id", type text}, {"opportunity_name", type text}, {"account_name", type text},
            {"industry", type text}, {"owner_name", type text}, {"region", type text}, {"team", type text},
            {"stage", type text}, {"stage_order", Int64.Type}, {"status", type text},
            {"amount", type number}, {"probability", Int64.Type}, {"weighted_amount", type number},
            {"forecast_category", type text}, {"lead_source", type text}, {"opp_type", type text},
            {"created_date", type date}, {"close_date", type date}, {"close_month", type date},
            {"close_quarter", type text}, {"days_in_stage", Int64.Type}, {"cycle_days", type number},
            {"is_closed", type logical}, {"is_won", type logical}, {"closed_last_12m", type text},
            {"snapshot_date", type date}
        },
        "en-US"
    ),
    // Keep only rows that are usable for reporting
    Filtered = Table.SelectRows(Typed, each [amount] <> null and [amount] > 0 and [region] <> "Unassigned"),
    AddedAgeBucket = Table.AddColumn(
        Filtered, "stage_age_bucket",
        each if [status] <> "Open" then "Closed"
             else if [days_in_stage] <= 15 then "0-15"
             else if [days_in_stage] <= 30 then "16-30"
             else if [days_in_stage] <= 60 then "31-60"
             else if [days_in_stage] <= 90 then "61-90" else "90+",
        type text
    )
in
    AddedAgeBucket
