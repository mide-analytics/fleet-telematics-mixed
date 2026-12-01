// fact_rule_whatif - Power Query M (DataFolder = folder holding the processed CSVs)
let
    Source = Csv.Document(File.Contents(DataFolder & "fact_rule_whatif.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    BlanksToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted)),
    Typed = Table.TransformColumnTypes(BlanksToNull, {{"rule_id", type text}, {"month_start", type date}, {"ratio_bucket", type number}, {"is_genuine", Int64.Type}, {"noise_source", type text}, {"candidates", Int64.Type}}, "en-US")
in
    Typed
