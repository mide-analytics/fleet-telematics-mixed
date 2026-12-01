// dim_rule - Power Query M (DataFolder = folder holding the processed CSVs)
let
    Source = Csv.Document(File.Contents(DataFolder & "dim_rule.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    BlanksToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted)),
    Typed = Table.TransformColumnTypes(BlanksToNull, {{"rule_id", type text}, {"rule_name", type text}, {"category", type text}, {"default_severity", type text}, {"unit", type text}, {"v1_threshold", type number}, {"v2_threshold", type number}, {"safety_weight", type number}, {"v1_logic", type text}, {"v2_logic", type text}, {"rule_order", Int64.Type}, {"rule_label", type text}}, "en-US")
in
    Typed
