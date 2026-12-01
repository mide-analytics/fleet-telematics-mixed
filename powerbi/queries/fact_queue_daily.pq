// fact_queue_daily - Power Query M (DataFolder = folder holding the processed CSVs)
let
    Source = Csv.Document(File.Contents(DataFolder & "fact_queue_daily.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    BlanksToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted)),
    Typed = Table.TransformColumnTypes(BlanksToNull, {{"date", type date}, {"rule_id", type text}, {"depot_id", type text}, {"alerts_raised", Int64.Type}, {"auto_closed", Int64.Type}, {"needs_review", Int64.Type}, {"reviewed", Int64.Type}, {"sla_breaches", Int64.Type}, {"backlog_eod", Int64.Type}}, "en-US")
in
    Typed
