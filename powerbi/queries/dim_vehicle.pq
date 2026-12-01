// dim_vehicle - Power Query M (DataFolder = folder holding the processed CSVs)
let
    Source = Csv.Document(File.Contents(DataFolder & "dim_vehicle.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    BlanksToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted)),
    Typed = Table.TransformColumnTypes(BlanksToNull, {{"vehicle_id", type text}, {"device_serial", type text}, {"depot_id", type text}, {"vehicle_class", type text}, {"make_model", type text}, {"powertrain", type text}, {"model_year", Int64.Type}, {"has_tail_lift", type logical}, {"refrigerated", type logical}, {"in_service_date", type date}, {"out_of_service_date", type date}, {"firmware_at_start", type text}, {"firmware_current", type text}, {"firmware_upgraded_on", type date}, {"class_group", type text}, {"status", type text}, {"class_order", Int64.Type}, {"usage_policy", type text}, {"fuel_type", type text}, {"co2_gkm", type number}, {"electric_range_mi", type number}, {"p11d_gbp", type number}, {"list_price_gbp", type number}, {"bik_rate", type number}, {"home_charger", type logical}, {"tacho_fitted", type logical}, {"on_call_eligible", type logical}, {"lease_end", type date}, {"bik_value_gbp", type number}, {"class1a_nic_gbp", type number}, {"bik_band", type text}, {"bik_band_order", Int64.Type}, {"is_ev", Int64.Type}}, "en-US")
in
    Typed
