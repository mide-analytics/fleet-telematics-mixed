// fact_trip_daily - Power Query M (DataFolder = folder holding the processed CSVs)
let
    Source = Csv.Document(File.Contents(DataFolder & "fact_trip_daily.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    BlanksToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted)),
    Typed = Table.TransformColumnTypes(BlanksToNull, {{"vehicle_id", type text}, {"date", type date}, {"depot_id", type text}, {"driver_key", type text}, {"trips", Int64.Type}, {"stops", Int64.Type}, {"distance_mi", type number}, {"drive_min", type number}, {"idle_min", type number}, {"after_hours_min", type number}, {"fuel_l", type number}, {"energy_kwh", type number}, {"idle_fuel_l", type number}, {"private_mode_trips", Int64.Type}, {"gps_records_expected", Int64.Type}, {"gps_records_received", Int64.Type}, {"gps_gap_min", type number}, {"duplicate_records", Int64.Type}, {"late_records", Int64.Type}, {"firmware_version", type text}, {"private_mi", type number}, {"business_mi", type number}, {"on_call_day", type number}, {"charge_home_kwh", type number}, {"charge_depot_kwh", type number}, {"charge_public_kwh", type number}, {"charge_cost_gbp", type number}, {"co2_kg", type number}, {"idle_cost_gbp", type number}, {"fuel_cost_gbp", type number}, {"is_active", Int64.Type}}, "en-US")
in
    Typed
