// fact_fault - Power Query M (DataFolder = folder holding the processed CSVs)
let
    Source = Csv.Document(File.Contents(DataFolder & "fact_fault.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    BlanksToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted)),
    Typed = Table.TransformColumnTypes(BlanksToNull, {{"fault_id", type text}, {"vehicle_id", type text}, {"fault_ts", type datetime}, {"dtc_code", type text}, {"occurrences_24h", Int64.Type}, {"mil_on", Int64.Type}, {"date", type date}, {"depot_id", type text}, {"severity", type text}, {"system", type text}, {"is_high_critical", Int64.Type}}, "en-US")
in
    Typed
