// Threshold Multiplier - helper table
let
    Source = Table.FromList(List.Transform({10..40}, each Number.Round(_ * 0.05, 2)), Splitter.SplitByNothing(), {"Threshold Multiplier"}),
    Typed = Table.TransformColumnTypes(Source, {{"Threshold Multiplier", type number}})
in
    Typed
