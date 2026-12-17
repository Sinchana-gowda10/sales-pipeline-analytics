// Query "Quota": Finance quota by owner-month (clean, from the model).
let
    Source = Csv.Document(
        File.Contents(SourceFolder & "quota_owner_month_latest.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(
        Promoted,
        {{"owner_id", type text}, {"owner_name", type text}, {"region", type text}, {"month", type date}, {"quota", type number}},
        "en-US"
    )
in
    Typed
