// fact_dq_issue - Power Query M (DataFolder = folder holding the processed CSVs)
let
    Source = Csv.Document(File.Contents(DataFolder & "fact_dq_issue.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    BlanksToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted)),
    Typed = Table.TransformColumnTypes(BlanksToNull, {{"issue_id", type text}, {"date", type date}, {"vehicle_id", type text}, {"depot_id", type text}, {"firmware_version", type text}, {"issue_type", type text}, {"source", type text}, {"hours_affected", type number}, {"records_affected", Int64.Type}, {"days_to_resolve", type number}}, "en-US")
in
    Typed
