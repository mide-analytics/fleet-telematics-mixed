// fact_maintenance - Power Query M (DataFolder = folder holding the processed CSVs)
let
    Source = Csv.Document(File.Contents(DataFolder & "fact_maintenance.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    BlanksToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted)),
    Typed = Table.TransformColumnTypes(BlanksToNull, {{"vehicle_id", type text}, {"depot_id", type text}, {"inspection_type", type text}, {"last_completed", type date}, {"next_due", type date}, {"days_to_due", Int64.Type}, {"due_status", type text}, {"status_order", Int64.Type}, {"is_overdue", Int64.Type}}, "en-US")
in
    Typed
