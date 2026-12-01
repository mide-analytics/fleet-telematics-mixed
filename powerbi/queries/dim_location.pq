// dim_location - Power Query M (DataFolder = folder holding the processed CSVs)
let
    Source = Csv.Document(File.Contents(DataFolder & "dim_location.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    BlanksToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted)),
    Typed = Table.TransformColumnTypes(BlanksToNull, {{"location_id", type text}, {"location_name", type text}, {"location_type", type text}, {"latitude", type number}, {"longitude", type number}, {"depot_id", type text}, {"known_noise_hotspot", type logical}, {"noise_reason", type text}}, "en-US")
in
    Typed
