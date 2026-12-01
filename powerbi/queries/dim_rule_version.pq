// dim_rule_version - Power Query M (DataFolder = folder holding the processed CSVs)
let
    Source = Csv.Document(File.Contents(DataFolder & "dim_rule_version.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    BlanksToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted)),
    Typed = Table.TransformColumnTypes(BlanksToNull, {{"rule_version_id", type text}, {"rule_id", type text}, {"version", type text}, {"scope", type text}, {"effective_from", type date}, {"effective_to", type date}, {"threshold", type number}, {"unit", type text}, {"condition", type text}, {"change_ticket", type text}}, "en-US")
in
    Typed
