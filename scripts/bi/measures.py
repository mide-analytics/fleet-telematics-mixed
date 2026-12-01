"""Single source of truth for every DAX measure in the fleet telematics semantic model (all profiles).

Each entry: (display_folder, name, DAX expression, format_string or None, description).
Used by build_semantic_model.py (TMDL _Measures table) and exported to powerbi/Model.dax.
Profile-specific measures are appended by extra_measures() in scripts/profiles/<profile>.py.
SYNTHETIC DATA - all companies are fictional.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import config as C  # noqa: E402

PCT1 = "0.0%"
GBP0 = "\u00a3#,0"
INT = "#,0"
DEC1 = "#,0.0"
DEC2 = "#,0.00"
SAFETY_K = 12          # score = 100 - 12 x weighted genuine events per 1,000 miles
PRE, POST = "Pre-change (v1.0)", "Post-change (v2.0)"
WORK_HRS_MONTH = 37.5 * 52 / 12

M = []


def m(folder, name, dax, fmt=None, desc=""):
    M.append((folder, name, dax.strip("\n"), fmt, desc))


def arrow(expr, fmt, suffix):
    return f"""
VAR x = {expr}
RETURN
    IF ( ISBLANK ( x ), BLANK (), IF ( x >= 0, "\u25b2 ", "\u25bc " ) & FORMAT ( ABS ( x ), "{fmt}" ) & "{suffix}" )
"""


# ---------------------------------------------------------------- 1 Alerts & triage
F = "1 Alerts & triage"
m(F, "Alerts Raised", "COUNTROWS ( fact_exception )", INT, "Exception events raised by the active rule version (incl. duplicates)")
m(F, "Alerts Needing Review", "CALCULATE ( [Alerts Raised], fact_exception[is_auto_closed] = 0 )", INT, "Raised minus auto-closed duplicates")
m(F, "Auto-Closed", "SUM ( fact_exception[is_auto_closed] )", INT, "Duplicate re-raises closed automatically")
m(F, "Alerts Reviewed", "SUM ( fact_exception[is_reviewed] )", INT, "Alerts with an analyst decision")
m(F, "False Positives", "SUM ( fact_exception[is_false_positive] )", INT)
m(F, "Genuine Breaches", "SUM ( fact_exception[is_genuine] )", INT, "Analyst-confirmed genuine breaches")
m(F, "Escalated to Line Manager", "SUM ( fact_exception[is_escalated] )", INT)
m(F, "Open Alerts", "SUM ( fact_exception[is_open] )", INT, "Raised, not auto-closed and not yet reviewed")
m(F, "FP Rate %", "DIVIDE ( [False Positives], [Alerts Reviewed] )", PCT1, "False positives / analyst-reviewed alerts")
m(F, "Genuine Rate %", "DIVIDE ( [Genuine Breaches], [Alerts Reviewed] )", PCT1)
m(F, "Escalation Rate %", "DIVIDE ( [Escalated to Line Manager], [Alerts Reviewed] )", PCT1)
m(F, "Days in View", "COUNTROWS ( dim_date )", INT)
m(F, "Alerts per Day", "DIVIDE ( [Alerts Raised], [Days in View] )", INT)
m(F, "Genuine per Day", "DIVIDE ( [Genuine Breaches], [Days in View] )", DEC1)
m(F, "SLA Met %", "AVERAGE ( fact_exception[sla_met] )", PCT1, "Reviewed within the severity SLA (High 4 h, Medium 24 h, Low 72 h)")
m(F, "Avg Hours to Triage", "AVERAGE ( fact_exception[triage_hours] )", DEC1)
m(F, "Median Hours to Triage", "MEDIAN ( fact_exception[triage_hours] )", DEC1)
m(F, "P90 Hours to Triage", "PERCENTILEX.INC ( FILTER ( fact_exception, NOT ISBLANK ( fact_exception[triage_hours] ) ), fact_exception[triage_hours], 0.9 )", DEC1)
m(F, "Backlog (end of period)", "CALCULATE ( SUM ( fact_queue_daily[backlog_eod] ), LASTDATE ( dim_date[date] ) )", INT,
  "Alerts awaiting triage at the end of the last day in context")
m(F, "Peak Backlog", "MAXX ( VALUES ( dim_date[date] ), CALCULATE ( SUM ( fact_queue_daily[backlog_eod] ) ) )", INT)
m(F, "Queue Raised", "SUM ( fact_queue_daily[alerts_raised] )", INT)
m(F, "Queue Reviewed", "SUM ( fact_queue_daily[reviewed] )", INT)
m(F, "SLA Breaches", "SUM ( fact_queue_daily[sla_breaches] )", INT)
m(F, "Analyst Hours", "SUM ( fact_exception[review_minutes] ) / 60", INT, f"Reviewed alerts x {C.ANALYST_MIN_PER_REVIEW} min average handling time")
m(F, "Avg Days to LM Close", "AVERAGE ( fact_exception[lm_days] )", DEC1)
m(F, "Private-Mode Alerts", "CALCULATE ( [Alerts Raised], fact_exception[location_suppressed] = TRUE () )", INT)
m(F, "Location Longitude", "IF ( [Alerts Raised] > 0, AVERAGE ( dim_location[longitude] ) )", "0.000")
m(F, "Location Latitude", "IF ( [Alerts Raised] > 0, AVERAGE ( dim_location[latitude] ) )", "0.000")
m(F, "Triage Stage Count", """
SWITCH (
    SELECTEDVALUE ( _Stage_Triage[Stage Order] ),
    1, [Alerts Raised],
    2, [Alerts Needing Review],
    3, [Alerts Reviewed],
    4, [Genuine Breaches],
    5, [Escalated to Line Manager]
)""", INT, "Funnel value for the disconnected triage stage table")
m(F, "SLA Target Label", """
VAR x = [SLA Met %]
RETURN IF ( ISBLANK ( x ), BLANK (), IF ( x >= 0.9, "\u2714 on target (>= 90%)", "\u2716 below 90% target" ) )""")
m(F, "Backlog Label", """ "Peak in view: " & FORMAT ( [Peak Backlog], "#,0" ) """)
m(F, "Triage Speed Label", """ "Median " & FORMAT ( [Median Hours to Triage], "0.0" ) & " h | P90 " & FORMAT ( [P90 Hours to Triage], "#,0" ) & " h" """)

# ---------------------------------------------------------------- 2 Rule tuning
F = "2 Rule tuning"
m(F, "FP Rate Pre", f'CALCULATE ( [FP Rate %], dim_date[rule_period] = "{PRE}" )', PCT1)
m(F, "FP Rate Post", f'CALCULATE ( [FP Rate %], dim_date[rule_period] = "{POST}" )', PCT1)
m(F, "FP Rate Change (pp)", "( [FP Rate Post] - [FP Rate Pre] ) * 100", "+0.0;-0.0", "Percentage-point change after " + C.P["ruleset"])
m(F, "Alerts per Day Pre", f'CALCULATE ( [Alerts per Day], dim_date[rule_period] = "{PRE}" )', INT)
m(F, "Alerts per Day Post", f'CALCULATE ( [Alerts per Day], dim_date[rule_period] = "{POST}" )', INT)
m(F, "Alert Volume Change %", "DIVIDE ( [Alerts per Day Post] - [Alerts per Day Pre], [Alerts per Day Pre] )", "+0.0%;-0.0%")
m(F, "Genuine per Day Pre", f'CALCULATE ( [Genuine per Day], dim_date[rule_period] = "{PRE}" )', DEC1)
m(F, "Genuine per Day Post", f'CALCULATE ( [Genuine per Day], dim_date[rule_period] = "{POST}" )', DEC1)
m(F, "Genuine Detection Retained %", "DIVIDE ( [Genuine per Day Post], [Genuine per Day Pre] )", PCT1,
  "Genuine breaches per day after the change / before (detection kept)")
m(F, "Reviews per Day Pre", f'CALCULATE ( DIVIDE ( [Alerts Needing Review], [Days in View] ), dim_date[rule_period] = "{PRE}" )', INT)
m(F, "Reviews per Day Post", f'CALCULATE ( DIVIDE ( [Alerts Needing Review], [Days in View] ), dim_date[rule_period] = "{POST}" )', INT)
m(F, "Analyst Hours Saved per Month", f"( [Reviews per Day Pre] - [Reviews per Day Post] ) * 30.44 * {C.ANALYST_MIN_PER_REVIEW} / 60", INT)
m(F, "FTE Released", f"DIVIDE ( [Analyst Hours Saved per Month], {WORK_HRS_MONTH:.1f} )", DEC1, "Hours saved / 162.5 contracted hours per month")
m(F, "FP Change Label", arrow("[FP Rate Change (pp)]", "0.0", " pp after " + C.P["ruleset"]))
m(F, "Volume Change Label", arrow("[Alert Volume Change %]", "0%", " alerts per day"))
m(F, "Retention Label", """ FORMAT ( [Genuine per Day Pre], "0" ) & " \u2192 " & FORMAT ( [Genuine per Day Post], "0" ) & " genuine / day" """)
m(F, "FTE Label", """ FORMAT ( [FTE Released], "0.0" ) & " FTE of review time released" """)
m(F, "FP Bar Colour", f'IF ( [FP Rate %] > 0.5, "{"#A751D9"}", IF ( [FP Rate %] > 0.3, "{"#D3A8EC"}", "{"#5CCBF5"}" ) )')
# what-if
m(F, "Threshold Multiplier Value", "SELECTEDVALUE ( 'Threshold Multiplier'[Threshold Multiplier], 1 )", "0%",
  "What-if: rule threshold as a % of the live v2.0 threshold")
m(F, "What-if Alerts", """
VAR t = [Threshold Multiplier Value]
RETURN CALCULATE ( SUM ( fact_rule_whatif[candidates] ), fact_rule_whatif[ratio_bucket] >= t - 0.0001 )""", INT,
  "Replayed candidate detections that would fire at the chosen threshold (live v2.0 exemptions applied)")
m(F, "What-if Genuine", """
VAR t = [Threshold Multiplier Value]
RETURN CALCULATE ( SUM ( fact_rule_whatif[candidates] ), fact_rule_whatif[ratio_bucket] >= t - 0.0001, fact_rule_whatif[is_genuine] = 1 )""", INT)
m(F, "What-if False Positives", "[What-if Alerts] - [What-if Genuine]", INT)
m(F, "What-if FP Rate %", "DIVIDE ( [What-if False Positives], [What-if Alerts] )", PCT1)
m(F, "What-if Months", "DISTINCTCOUNT ( fact_rule_whatif[month_start] )", INT)
m(F, "What-if Alerts per Month", "DIVIDE ( [What-if Alerts], [What-if Months] )", INT)
m(F, "Live Alerts per Month (replay)", """
DIVIDE ( CALCULATE ( SUM ( fact_rule_whatif[candidates] ), fact_rule_whatif[ratio_bucket] >= 0.9999 ), [What-if Months] )""", INT)
m(F, "What-if vs Live %", "DIVIDE ( [What-if Alerts per Month] - [Live Alerts per Month (replay)], [Live Alerts per Month (replay)] )", "+0.0%;-0.0%")
m(F, "What-if Genuine Capture %", """
DIVIDE ( [What-if Genuine], CALCULATE ( SUM ( fact_rule_whatif[candidates] ), fact_rule_whatif[is_genuine] = 1 ) )""", PCT1,
  "Share of all genuine candidates (>= 50% of threshold) still caught")
m(F, "Replay Genuine at or above", """
VAR b = MAX ( fact_rule_whatif[ratio_bucket] )
RETURN CALCULATE ( SUM ( fact_rule_whatif[candidates] ), fact_rule_whatif[is_genuine] = 1,
                   FILTER ( ALL ( fact_rule_whatif[ratio_bucket] ), fact_rule_whatif[ratio_bucket] >= b ) )""", INT)
m(F, "Replay False Positives at or above", """
VAR b = MAX ( fact_rule_whatif[ratio_bucket] )
RETURN CALCULATE ( SUM ( fact_rule_whatif[candidates] ), fact_rule_whatif[is_genuine] = 0,
                   FILTER ( ALL ( fact_rule_whatif[ratio_bucket] ), fact_rule_whatif[ratio_bucket] >= b ) )""", INT)
m(F, "What-if Label", """
"At " & FORMAT ( [Threshold Multiplier Value], "0%" ) & " of live threshold: " & FORMAT ( [What-if Alerts per Month], "#,0" ) & " alerts / month, FP " & FORMAT ( [What-if FP Rate %], "0%" ) & ", genuine capture " & FORMAT ( [What-if Genuine Capture %], "0.0%" )""")

# ---------------------------------------------------------------- 3 Operations
F = "3 Operations"
m(F, "Fleet Size (latest day)", "CALCULATE ( COUNTROWS ( fact_trip_daily ), LASTDATE ( dim_date[date] ) )", INT, "In-service vehicles on the last day in context")
m(F, "Active Vehicle-Days", "SUM ( fact_trip_daily[is_active] )", INT)
m(F, "Vehicle-Days In Service", "COUNTROWS ( fact_trip_daily )", INT)
m(F, "Utilisation %", """
DIVIDE (
    CALCULATE ( SUM ( fact_trip_daily[is_active] ), dim_date[is_working_day] = TRUE () ),
    CALCULATE ( COUNTROWS ( fact_trip_daily ), dim_date[is_working_day] = TRUE () )
)""", PCT1, "Active / in-service vehicle-days on working days (Mon-Fri excl. bank holidays)")
m(F, "Miles", "SUM ( fact_trip_daily[distance_mi] )", INT)
m(F, "Miles per Active Day", "DIVIDE ( [Miles], [Active Vehicle-Days] )", DEC1)
m(F, "Fuel Litres", "SUM ( fact_trip_daily[fuel_l] )", INT)
m(F, "Energy kWh", "SUM ( fact_trip_daily[energy_kwh] )", INT)
m(F, "CO2 Tonnes", "SUM ( fact_trip_daily[co2_kg] ) / 1000", INT, C.P.get("co2_note", "DESNZ 2024 factors: diesel 2.513 kg/L, grid 0.207 kg/kWh"))
m(F, "CO2 g per Mile", "DIVIDE ( SUM ( fact_trip_daily[co2_kg] ) * 1000, [Miles] )", INT)
m(F, "Diesel MPG", f"""
DIVIDE ( CALCULATE ( [Miles], dim_vehicle[powertrain] = "Diesel" ), CALCULATE ( [Fuel Litres], dim_vehicle[powertrain] = "Diesel" ) / {C.L_PER_UK_GALLON} )""", DEC1)
m(F, "Idle Hours", "SUM ( fact_trip_daily[idle_min] ) / 60", INT)
m(F, "Idle Share %", "DIVIDE ( SUM ( fact_trip_daily[idle_min] ), SUM ( fact_trip_daily[idle_min] ) + SUM ( fact_trip_daily[drive_min] ) )", PCT1)
m(F, "Idle Cost", "SUM ( fact_trip_daily[idle_cost_gbp] )", GBP0, f"Idle fuel x \u00a3{C.DIESEL_GBP_PER_L:.2f}/L (bunkered, ex-VAT)")
m(F, "Fuel Cost", "SUM ( fact_trip_daily[fuel_cost_gbp] )", GBP0)
m(F, "Stops", "SUM ( fact_trip_daily[stops] )", INT)
m(F, "Utilisation Target Label", """
VAR x = [Utilisation %]
RETURN IF ( ISBLANK ( x ), BLANK (), IF ( x >= 0.85, "\u2714 target >= 85%", "\u2716 target >= 85%" ) )""")
m(F, "Idle Label", """ FORMAT ( [Idle Share %], "0.0%" ) & " of engine-on time idling" """)
m(F, "CO2 Label", """ FORMAT ( [CO2 g per Mile], "#,0" ) & " g CO2e / mile" """)

# ---------------------------------------------------------------- 4 Driver safety
F = "4 Driver safety"
m(F, "Genuine Weighted Events", "SUM ( fact_exception[genuine_weight] )", DEC1, "Genuine safety events weighted by severity (rule safety weight)")
m(F, "Raw Weighted Events", "SUM ( fact_exception[raw_weight] )", DEC1, "All raised safety alerts (before triage), weighted")
m(F, "Genuine per 1k mi", "DIVIDE ( [Genuine Breaches], [Miles] / 1000 )", DEC2)
m(F, "Safety Score", f"""
VAR mi = [Miles]
RETURN IF ( mi > 0, MAX ( 0, 100 - {SAFETY_K} * DIVIDE ( [Genuine Weighted Events], mi / 1000 ) ) )""", DEC1,
  "100 - 12 x weighted genuine safety events per 1,000 miles (validated alerts only)")
m(F, "Raw Alert Score", f"""
VAR mi = [Miles]
RETURN IF ( mi > 0, MAX ( 0, 100 - {SAFETY_K} * DIVIDE ( [Raw Weighted Events], mi / 1000 ) ) )""", DEC1,
  "Same formula on unvalidated alerts - what drivers would be scored on without triage")
m(F, "Driver Miles (scorecard)", """
IF ( SELECTEDVALUE ( dim_driver[driver_key] ) = "UNASSIGNED", BLANK (), IF ( [Miles] >= 1000, [Miles] ) )""", INT)
m(F, "Driver Safety Score", "IF ( NOT ISBLANK ( [Driver Miles (scorecard)] ), [Safety Score] )", DEC1)
m(F, "Driver Raw Alert Score", "IF ( NOT ISBLANK ( [Driver Miles (scorecard)] ), [Raw Alert Score] )", DEC1)
m(F, "Driver Genuine Events", "IF ( NOT ISBLANK ( [Driver Miles (scorecard)] ), [Genuine Breaches] + 0 )", INT)
m(F, "Driver Genuine per 1k mi", "IF ( NOT ISBLANK ( [Driver Miles (scorecard)] ), [Genuine per 1k mi] + 0 )", DEC2)
m(F, "High-Risk Drivers (validated)", """
COUNTROWS ( FILTER ( VALUES ( dim_driver[driver_key] ), dim_driver[driver_key] <> "UNASSIGNED" && [Miles] >= 1000 && [Safety Score] < 70 ) )""", INT,
  "Drivers (>= 1,000 mi) scoring below 70 on validated events")
m(F, "High-Risk Drivers (raw alerts)", """
COUNTROWS ( FILTER ( VALUES ( dim_driver[driver_key] ), dim_driver[driver_key] <> "UNASSIGNED" && [Miles] >= 1000 && [Raw Alert Score] < 70 ) )""", INT)
m(F, "Drivers Misflagged by Raw Alerts", """
COUNTROWS ( FILTER ( VALUES ( dim_driver[driver_key] ), dim_driver[driver_key] <> "UNASSIGNED" && [Miles] >= 1000 && [Raw Alert Score] < 70 && [Safety Score] >= 70 ) )""", INT,
  "Would be wrongly labelled high-risk if scored on raw alerts")
for rid, label in C.SCEN.RATE_MEASURES:
    m(F, f"{label} per 1k mi", f'DIVIDE ( CALCULATE ( [Genuine Breaches], dim_rule[rule_id] = "{rid}" ), [Miles] / 1000 )', "#,0.000")
m(F, "Safety Target Label", """
VAR x = [Safety Score]
RETURN IF ( ISBLANK ( x ), BLANK (), IF ( x >= 85, "\u2714 target >= 85", "\u2716 target >= 85" ) )""")
m(F, "Misflag Label", """ FORMAT ( [Drivers Misflagged by Raw Alerts], "#,0" ) & " drivers misflagged by raw alerts" """)

# ---------------------------------------------------------------- 5 Data quality & governance
F = "5 Data quality & governance"
m(F, "GPS Completeness %", "DIVIDE ( SUM ( fact_trip_daily[gps_records_received] ), SUM ( fact_trip_daily[gps_records_expected] ) )", "0.00%",
  "Received / expected GPS LogRecords while driving")
m(F, "GPS Gap Hours", "SUM ( fact_trip_daily[gps_gap_min] ) / 60", INT)
m(F, "Gap Min per 100 Drive Hours", "DIVIDE ( SUM ( fact_trip_daily[gps_gap_min] ), SUM ( fact_trip_daily[drive_min] ) / 60 ) * 100", DEC1)
m(F, "Duplicate Record %", "DIVIDE ( SUM ( fact_trip_daily[duplicate_records] ), SUM ( fact_trip_daily[gps_records_received] ) )", "0.00%")
m(F, "Late Record %", "DIVIDE ( SUM ( fact_trip_daily[late_records] ), SUM ( fact_trip_daily[gps_records_received] ) )", "0.00%")
m(F, "Unassigned Driver %", """
DIVIDE ( CALCULATE ( [Active Vehicle-Days], fact_trip_daily[driver_key] = "UNASSIGNED" ), [Active Vehicle-Days] )""", "0.0%")
m(F, "Data Quality Score", """
100 * ( 0.55 * [GPS Completeness %] + 0.15 * ( 1 - [Duplicate Record %] ) + 0.15 * ( 1 - [Late Record %] ) + 0.15 * ( 1 - [Unassigned Driver %] ) )""", DEC1,
  "Composite: 55% completeness, 15% each duplicates, latency, driver ID")
m(F, "DQ Issues", "COUNTROWS ( fact_dq_issue )", INT)
m(F, "Devices with Issues", "DISTINCTCOUNT ( fact_dq_issue[vehicle_id] )", INT)
m(F, "Device Offline Hours", 'CALCULATE ( SUM ( fact_dq_issue[hours_affected] ), fact_dq_issue[issue_type] = "Device not communicating > 24 h" )', INT)
m(F, "Avg Days to Resolve", 'CALCULATE ( AVERAGE ( fact_dq_issue[days_to_resolve] ), fact_dq_issue[source] = "Device issue log" )', DEC1)
m(F, "Pseudonymised Driver Coverage %", """
DIVIDE ( COUNTROWS ( FILTER ( dim_driver, LEFT ( dim_driver[driver_key], 4 ) = "DRV-" ) ), COUNTROWS ( FILTER ( dim_driver, dim_driver[driver_key] <> "UNASSIGNED" ) ) )""", PCT1)
m(F, "Privacy Controls In Place", 'CALCULATE ( COUNTROWS ( ref_privacy_controls ), ref_privacy_controls[status] = "In place" )', INT)
m(F, "Completeness Target Label", """
VAR x = [GPS Completeness %]
RETURN IF ( ISBLANK ( x ), BLANK (), IF ( x >= 0.985, "\u2714 target >= 98.5%", "\u2716 target >= 98.5%" ) )""")
m(F, "Privacy Label", """ FORMAT ( [Private-Mode Alerts], "#,0" ) & " alerts with GPS withheld" """)
m(F, "Control Status Colour", """
SWITCH ( SELECTEDVALUE ( ref_privacy_controls[status] ), "In place", "#BDEAFB", "Review due", "#D3A8EC", "#FFFFFF" )""")

# ---------------------------------------------------------------- 6 Vehicle health
F = "6 Vehicle health"
m(F, "DTC Events", "COUNTROWS ( fact_fault )", INT)
m(F, "High/Critical DTCs", "SUM ( fact_fault[is_high_critical] )", INT)
m(F, "Vehicle-Years", "[Vehicle-Days In Service] / 365.25", DEC1)
m(F, "HC DTC per 100 Vehicle-Years", "DIVIDE ( [High/Critical DTCs], [Vehicle-Years] ) * 100", DEC1)
m(F, "Inspection Items", "COUNTROWS ( fact_maintenance )", INT)
m(F, "Overdue Inspections", "SUM ( fact_maintenance[is_overdue] )", INT)
m(F, "Due in 14 Days", 'CALCULATE ( COUNTROWS ( fact_maintenance ), fact_maintenance[due_status] = "Due in 0-14 days" )', INT)
m(F, "Inspection Compliance %", "1 - DIVIDE ( [Overdue Inspections], [Inspection Items] )", PCT1)
m(F, "Vehicles with Overdue Item", "CALCULATE ( DISTINCTCOUNT ( fact_maintenance[vehicle_id] ), fact_maintenance[is_overdue] = 1 )", INT)
m(F, "Overdue Label", """ FORMAT ( [Due in 14 Days], "#,0" ) & " more due within 14 days" """)

# ---------------------------------------------------------------- 0 Executive scorecard
F = "0 Executive"
m(F, "Scorecard Actual", """
SWITCH (
    SELECTEDVALUE ( ref_kpi_targets[kpi_order] ),
    1, FORMAT ( [Utilisation %], "0.0%" ),
    2, FORMAT ( [FP Rate %], "0.0%" ),
    3, FORMAT ( [SLA Met %], "0.0%" ),
    4, FORMAT ( [Safety Score], "0.0" ),
    5, FORMAT ( [GPS Completeness %], "0.00%" ),
    6, FORMAT ( [Overdue Inspections], "#,0" ) & " (" & FORMAT ( 1 - [Inspection Compliance %], "0.0%" ) & ")",
    7, FORMAT ( [Idle Share %], "0.0%" ),
    8, FORMAT ( CALCULATE ( [SLA Met %], fact_exception[is_genuine] = 1 ), "0.0%" )
)""")
m(F, "Scorecard Status", """
VAR k = SELECTEDVALUE ( ref_kpi_targets[kpi_order] )
VAR ok =
    SWITCH ( k,
        1, [Utilisation %] >= 0.85,
        2, [FP Rate %] <= 0.30,
        3, [SLA Met %] >= 0.90,
        4, [Safety Score] >= 85,
        5, [GPS Completeness %] >= 0.985,
        6, 1 - [Inspection Compliance %] <= 0.01,
        7, [Idle Share %] <= 0.12,
        8, CALCULATE ( [SLA Met %], fact_exception[is_genuine] = 1 ) >= 0.95 )
VAR watch =
    SWITCH ( k,
        1, [Utilisation %] >= 0.82,
        2, [FP Rate %] <= 0.40,
        3, [SLA Met %] >= 0.80,
        4, [Safety Score] >= 80,
        5, [GPS Completeness %] >= 0.98,
        6, 1 - [Inspection Compliance %] <= 0.02,
        7, [Idle Share %] <= 0.14,
        8, CALCULATE ( [SLA Met %], fact_exception[is_genuine] = 1 ) >= 0.90 )
RETURN IF ( ISBLANK ( k ), BLANK (), IF ( ok, "On track", IF ( watch, "Watch", "Action" ) ) )""")
m(F, "Scorecard Colour", """
SWITCH ( [Scorecard Status], "On track", "#BDEAFB", "Watch", "#D3A8EC", "Action", "#351049", "#FFFFFF" )""")
m(F, "Scorecard Font Colour", 'IF ( [Scorecard Status] = "Action", "#FFFFFF", "#1E293B" )')

# ---------------------------------------------------------------- helpers added for visuals
m("2 Rule tuning", "False Positives (noise)", "VAR x = [False Positives] RETURN IF ( x > 0, x )", INT, "False positives, blank when zero (hides non-noise categories)")
m("6 Vehicle health", "Overdue Inspections (non-zero)", "VAR x = [Overdue Inspections] RETURN IF ( x > 0, x )", INT)

# ---------------------------------------------------------------- profile-specific measures (fleet mix, EV, BIK ...)
if hasattr(C.SCEN, "extra_measures"):
    C.SCEN.extra_measures(m, {"PCT1": PCT1, "GBP0": GBP0, "INT": INT, "DEC1": DEC1, "DEC2": DEC2})
