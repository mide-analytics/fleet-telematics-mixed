// dim_depot - Power Query M (DataFolder = folder holding the processed CSVs)
let
    Source = Csv.Document(File.Contents(DataFolder & "dim_depot.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    BlanksToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted)),
    Typed = Table.TransformColumnTypes(BlanksToNull, {{"depot_id", type text}, {"depot_name", type text}, {"region", type text}, {"nation", type text}, {"latitude", type number}, {"longitude", type number}, {"operating_pattern", type text}, {"is_pilot_depot", type logical}, {"pilot_label", type text}}, "en-US")
in
    Typed
