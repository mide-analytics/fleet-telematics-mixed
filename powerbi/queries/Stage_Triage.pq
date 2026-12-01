// _Stage_Triage - helper table
let
    Source = #table(type table [Stage = text, #"Stage Order" = Int64.Type], {{"1 Raised", 1}, {"2 Needing review", 2}, {"3 Analyst-reviewed", 3}, {"4 Genuine breach", 4}, {"5 Escalated to line manager", 5}})
in
    Source
