"""Power BI page definitions for the "logistics" profile (Option B - Veltara Logistics).

Six pages built with the shared layout kit (scripts/bi/report_kit.py); narratives quote reports/findings.json.
SYNTHETIC DATA - Veltara Logistics is a fictional company.
"""
import json
import os

from report_kit import *  # noqa: F401,F403

FOOTER = P_FOOTER = __import__("config").P["pbi_footer"]
_F = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "reports", "findings.json")))

Fp, Fq = _F["pre"], _F["post"]
PAGES = []

# 0 ---------------------------------------------------------------- Executive overview
c3 = cols(3)
wide = c3[0][1] + GUT + c3[1][1]
PAGES.append({
    "name": "p0_executive_overview", "display": "Executive Overview",
    "visuals": header("Veltara Logistics | Fleet Telematics at a Glance",
                      "1,200-vehicle UK delivery fleet, Nov-2024 to Oct-2026 - utilisation, safety, alert load and the RS-2026.1 rule change")
    + slicer_row()
    + kpi_band([
        ("Fleet in service (latest day)", "Fleet Size (latest day)", None),
        ("Utilisation (working days)", "Utilisation %", "Utilisation Target Label"),
        ("Miles driven", "Miles", "CO2 Label"),
        ("Fleet safety score (validated)", "Safety Score", "Safety Target Label"),
        ("Alerts per day", "Alerts per Day", "Volume Change Label"),
        ("False-positive rate", "FP Rate %", "FP Change Label"),
    ])
    + [
        V("columnChart", c3[0][0], ROW1, wide, ROW_H,
          title=f"RS-2026.1 cut alert volume by {abs(_F['alert_volume_change']) * 100:.0f}% while genuine breaches held at ~{Fq['genuine_per_day']:.0f} a day",
          subtitle="Alerts raised per month by triage outcome (drill up to quarter / year from the visual header)",
          roles={"Category": MONTH, "Series": [C("fact_exception", "outcome_group", "Outcome")], "Y": [Me("Alerts Raised")]},
          name="col_alert_outcomes"),
        V("tableEx", c3[2][0], ROW1, c3[2][1], ROW_H,
          title="KPI scorecard vs target",
          subtitle="Pale blue = on track, lavender = watch, plum = action (period in view)",
          roles={"Values": [C("ref_kpi_targets", "kpi", "KPI"), C("ref_kpi_targets", "target", "Target"),
                            Me("Scorecard Actual", "Actual"), Me("Scorecard Status", "Status")]},
          sort=asc(C("ref_kpi_targets", "kpi")),
          objects=measure_colour("Scorecard Colour", container="values", prop="backColor", metadata="_Measures.Scorecard Status",
                                 extra=[("Scorecard Font Colour", "fontColor")]),
          name="scorecard"),
        V("lineClusteredColumnComboChart", c3[0][0], ROW2, c3[0][1], ROW_H,
          title=f"Fleet utilisation averages {pct(_F['utilisation'], 1)} of working days (target 85%)",
          subtitle="Columns: miles driven | Line: utilisation % (working days)",
          roles={"Category": MONTH, "Y": [Me("Miles")], "Y2": [Me("Utilisation %")]}, name="combo_miles_util"),
        V("clusteredBarChart", c3[1][0], ROW2, c3[1][1], ROW_H,
          title="Safety score by depot (validated breaches only)",
          subtitle="100 - 12 x weighted genuine events per 1,000 miles; target 85",
          roles={"Category": [C("dim_depot", "depot_name", "Depot")], "Y": [Me("Safety Score")]},
          sort=asc(Me("Safety Score")), labels=True, name="bar_safety_depot"),
    ]
    + story(c3[2][0], ROW2, c3[2][1], ROW_H, [
        ("WHAT CHANGED", f"Rule set RS-2026.1 (fleet-wide 2 Feb 2026) took the false-positive rate from {pct(Fp['fp_rate'])} to {pct(Fq['fp_rate'])} "
                         f"and alerts from {Fp['alerts_per_day']:.0f} to {Fq['alerts_per_day']:.0f} a day."),
        ("WHY IT MATTERS", f"Genuine detection was kept ({pct(_F['genuine_retained'])} of the pre-change daily rate) and ~{_F['hours_saved_month']:.0f} analyst hours "
                           f"a month ({_F['fte_released']:.1f} FTE) were released from reviewing noise."),
        ("ACTION", f"Close the weekend triage gap (weekend SLA {pct(_F['post_sla_weekend'])}), repair 7 devices with loose OBD harnesses, "
                   "and re-run the DPIA before the next rule change."),
    ]),
})

# 1 ---------------------------------------------------------------- Alert triage control room
c3 = cols(3)
PAGES.append({
    "name": "p1_triage_control_room", "display": "Alert Triage Control Room",
    "visuals": header("Alert Triage Control Room",
                      "Daily Geotab exception queue: where alerts are raised, how they flow through triage, and whether the SLA is met")
    + slicer_row([(C("dim_rule", "rule_label", "Rule"), "sync_rule"), (C("fact_exception", "severity", "Severity"), "sync_severity")])
    + kpi_band([
        ("Alerts raised", "Alerts Raised", None),
        ("Open backlog (end of period)", "Backlog (end of period)", "Backlog Label"),
        ("Triage SLA met", "SLA Met %", "SLA Target Label"),
        ("Median hours to triage", "Median Hours to Triage", "Triage Speed Label"),
        ("Genuine breaches per day", "Genuine per Day", None),
        ("Escalated to line manager", "Escalated to Line Manager", None),
    ])
    + [
        V("scatterChart", c3[0][0], ROW1, c3[0][1], ROW_H,
          title="Where alerts are raised: depot gates and known hotspots stand out",
          subtitle="Locations plotted by longitude / latitude; bubble = alerts; colour = FP rate (darker = noisier). Click a bubble to filter.",
          roles={"Category": [C("dim_location", "location_name", "Location")], "X": [Me("Location Longitude", "Longitude")],
                 "Y": [Me("Location Latitude", "Latitude")], "Size": [Me("Alerts Raised")]},
          objects=gradient("FP Rate %", lo=PALE_BLUE, hi=PLUM, prop="fill", container="dataPoint"),
          axis=((-4.6, 0.8), (50.6, 56.1)), no_legend=True, name="map_alert_locations"),
        V("columnChart", c3[1][0], ROW1, c3[1][1], ROW_H,
          title="Alert queue by rule, weekly",
          subtitle="Alerts raised per week, stacked by rule (drill up to month / quarter / year)",
          roles={"Category": WEEK, "Series": [C("dim_rule", "rule_id", "Rule")], "Y": [Me("Queue Raised", "Alerts raised")]},
          name="col_queue_by_rule"),
        V("funnel", c3[2][0], ROW1, c3[2][1], ROW_H,
          title="Triage funnel: raised to escalated",
          subtitle="Auto-closed duplicates drop out at stage 2; analysts confirm genuine breaches at stage 4",
          roles={"Category": [C("_Stage_Triage", "Stage")], "Y": [Me("Triage Stage Count", "Alerts")]},
          sort=asc(C("_Stage_Triage", "Stage")), name="funnel_triage"),
        V("lineClusteredColumnComboChart", c3[0][0], ROW2, c3[0][1], ROW_H,
          title=f"Backlog peaked at {_F['peak_backlog']:,} alerts and cleared after the rule change",
          subtitle="Line: alerts awaiting triage at period end | Columns: reviews that breached SLA",
          roles={"Category": WEEK, "Y": [Me("SLA Breaches")], "Y2": [Me("Backlog (end of period)", "Backlog")]}, name="combo_backlog"),
        V("clusteredColumnChart", c3[1][0], ROW2, c3[1][1], ROW_H,
          title=f"Weekend alerts miss SLA: no triage cover on Saturday and Sunday",
          subtitle="SLA met % by day the alert was raised (High 4 h, Medium 24 h, Low 72 h)",
          roles={"Category": [C("dim_date", "day_of_week", "Day raised")], "Y": [Me("SLA Met %")]},
          sort=asc(C("dim_date", "day_of_week")), labels=True, name="col_sla_weekday"),
        V("tableEx", c3[2][0], ROW2, c3[2][1], ROW_H,
          title="Investigation worklist: top locations",
          subtitle="Sorted by alerts; high FP rate = tune or geofence, low FP rate = investigate the drivers",
          roles={"Values": [C("dim_location", "location_name", "Location"), C("dim_location", "location_type", "Type"),
                            Me("Alerts Raised", "Alerts"), Me("FP Rate %", "FP rate"), Me("Genuine Breaches", "Genuine")]},
          sort=desc(Me("Alerts Raised")), objects=gradient("FP Rate %", lo=TINT_LILAC, hi=VIOLET), name="table_worklist"),
    ],
})

# 2 ---------------------------------------------------------------- False positives & rule tuning
c3 = cols(3)
c4 = cols(4)
PAGES.append({
    "name": "p2_rule_tuning", "display": "False Positives & Rule Tuning",
    "visuals": header("False Positives & Rule Tuning (RS-2026.1)",
                      "Which rules and places generate noise, what the rule change achieved, and a threshold what-if replay")
    + slicer_row([(C("dim_rule", "rule_label", "Rule"), "sync_rule"),
                  (C("Threshold Multiplier", "Threshold Multiplier", "What-if threshold (% of live)"), "sync_whatif")], skip=("sync_period",))
    + kpi_band([
        ("FP rate before (v1.0)", "FP Rate Pre", None),
        ("FP rate after (v2.0)", "FP Rate Post", "FP Change Label"),
        ("Alerts per day after", "Alerts per Day Post", "Volume Change Label"),
        ("Genuine detection retained", "Genuine Detection Retained %", "Retention Label"),
        ("Analyst hours saved / month", "Analyst Hours Saved per Month", "FTE Label"),
    ])
    + [
        V("clusteredBarChart", c3[0][0], ROW1, c3[0][1], ROW_H,
          title="False-positive rate fell on every rule; seatbelt and speed humps almost eliminated",
          subtitle="FP rate by rule: lavender = before (v1.0), plum = after (v2.0)",
          roles={"Category": [C("dim_rule", "rule_label", "Rule")], "Y": [Me("FP Rate Pre", "Before (v1.0)"), Me("FP Rate Post", "After (v2.0)")]},
          sort=desc(Me("FP Rate Pre")), name="bar_fp_by_rule"),
        V("pivotTable", c3[1][0], ROW1, c3[1][1], ROW_H,
          title="FP rate heatmap: depot x rule",
          subtitle="Darker = noisier; use with the Rule period slicer on the previous pages",
          roles={"Rows": [C("dim_depot", "depot_name", "Depot")], "Columns": [C("dim_rule", "rule_id", "Rule")], "Values": [Me("FP Rate %")]},
          objects=gradient("FP Rate %", lo=TINT_LILAC, hi=VIOLET), name="matrix_fp_depot_rule"),
        V("clusteredBarChart", c3[2][0], ROW1, c3[2][1], ROW_H,
          title=f"Top noise sources: three causes made {pct(_F['top3_noise_share_pre'])} of pre-change false positives",
          subtitle="False positives by root cause tagged at triage (click a bar to filter the page)",
          roles={"Category": [C("fact_exception", "noise_source", "Noise source")], "Y": [Me("False Positives (noise)", "False positives")]},
          sort=desc(Me("False Positives (noise)")), labels=True, name="bar_noise_sources"),
        V("lineChart", c4[0][0], ROW2, c4[0][1], ROW_H,
          title=f"Pilot depots proved the change two months early ({pct(_F['pilot_fp_pilot_depots'])} vs {pct(_F['pilot_fp_other_depots'])})",
          subtitle="Monthly FP rate: pilot depots (Newbury, Southampton, from 1 Dec 2025) vs the rest",
          roles={"Category": MONTH, "Series": [C("dim_depot", "pilot_label", "Depot group")], "Y": [Me("FP Rate %")]}, name="line_fp_pilot"),
        V("card", c4[1][0], ROW2, c4[1][1], 110, title="What-if alerts per month", roles={"Values": [Me("What-if Alerts per Month")]},
          name="whatif_alerts", card_font=24),
        V("card", c4[1][0], ROW2 + 110 + 8, (c4[1][1] - 8) // 2, 110, title="What-if FP rate", roles={"Values": [Me("What-if FP Rate %")]},
          name="whatif_fp", card_font=22),
        V("card", c4[1][0] + (c4[1][1] - 8) // 2 + 8, ROW2 + 110 + 8, (c4[1][1] - 8) // 2, 110, title="Genuine capture",
          roles={"Values": [Me("What-if Genuine Capture %")]}, name="whatif_capture", card_font=22),
        V("card", c4[1][0], ROW2 + 236, c4[1][1], ROW_H - 236, title="Change vs live threshold",
          roles={"Values": [Me("What-if vs Live %")]}, name="whatif_delta", card_font=20, card_color=VIOLET),
        V("stackedAreaChart", c4[2][0], ROW2, c4[2][1], ROW_H,
          title="Replay curve: raising the threshold loses genuine breaches fast",
          subtitle="Candidates at or above each threshold (% of live v2.0); plum = genuine, sky = false positive",
          roles={"Category": [C("fact_rule_whatif", "ratio_bucket", "Threshold (% of live)")],
                 "Y": [Me("Replay Genuine at or above", "Genuine"), Me("Replay False Positives at or above", "False positive")]},
          sort=asc(C("fact_rule_whatif", "ratio_bucket")), name="area_replay_curve"),
        V("tableEx", c4[3][0], ROW2, c4[3][1], ROW_H,
          title="Rule change log (Geotab rule versions)",
          subtitle="Pilot CHG-2611 (NBY, SOU) then fleet-wide CHG-2624",
          roles={"Values": [C("dim_rule_version", "rule_id", "Rule"), C("dim_rule_version", "version", "Version"),
                            C("dim_rule_version", "scope", "Scope"), C("dim_rule_version", "threshold", "Threshold"),
                            C("dim_rule_version", "change_ticket", "Ticket")]},
          sort=asc(C("dim_rule_version", "rule_id")), name="table_rule_versions"),
    ],
})

# 3 ---------------------------------------------------------------- Driver safety
c3 = cols(3)
PAGES.append({
    "name": "p3_driver_safety", "display": "Driver Safety",
    "visuals": header("Driver Safety Scorecards",
                      "Validated (analyst-confirmed) safety events per 1,000 miles - speeding, harsh driving, seatbelt and idling; drivers are pseudonymised")
    + slicer_row([(C("dim_driver", "employment_type", "Employment"), "sync_employment")])
    + kpi_band([
        ("Fleet safety score", "Safety Score", "Safety Target Label"),
        ("Genuine events / 1k mi", "Genuine per 1k mi", None),
        ("Speeding / 1k mi", "Speeding per 1k mi", None),
        ("Harsh braking / 1k mi", "Harsh Braking per 1k mi", None),
        ("Seatbelt / 1k mi", "Seatbelt per 1k mi", None),
        ("High-risk drivers (score < 70)", "High-Risk Drivers (validated)", "Misflag Label"),
    ])
    + [
        V("lineChart", c3[0][0], ROW1, c3[0][1], ROW_H,
          title="Validated safety events per 1,000 miles by type",
          subtitle="Genuine breaches only - unaffected by the rule change noise",
          roles={"Category": MONTH, "Y": [Me("Speeding per 1k mi", "Speeding"), Me("Harsh Braking per 1k mi", "Harsh braking"),
                                         Me("Harsh Acceleration per 1k mi", "Harsh acceleration"), Me("Harsh Cornering per 1k mi", "Harsh cornering"),
                                         Me("Seatbelt per 1k mi", "Seatbelt")]}, name="line_events_type"),
        V("pivotTable", c3[1][0], ROW1, c3[1][1], ROW_H,
          title="Depot scorecard",
          subtitle="Darker safety score = better; compare speeding, seatbelt and idling",
          roles={"Rows": [C("dim_depot", "depot_name", "Depot")],
                 "Values": [Me("Safety Score", "Score"), Me("Genuine per 1k mi", "Events/1k mi"), Me("Speeding per 1k mi", "Speeding"),
                            Me("Seatbelt per 1k mi", "Seatbelt"), Me("Idle Share %", "Idle %")]},
          objects=gradient("Safety Score", lo=TINT_SKY, hi=PLUM), name="matrix_depot_scorecard"),
        V("clusteredBarChart", c3[2][0], ROW1, c3[2][1], ROW_H,
          title=f"Scoring raw alerts would understate safety by ~{_F['fleet_safety_score'] - _F['fleet_raw_score']:.0f} points",
          subtitle="Safety score by depot: plum = validated breaches, lavender = raw (untriaged) alerts",
          roles={"Category": [C("dim_depot", "depot_name", "Depot")], "Y": [Me("Safety Score", "Validated"), Me("Raw Alert Score", "Raw alerts")]},
          sort=asc(Me("Safety Score")), name="bar_raw_vs_validated"),
        V("tableEx", c3[0][0], ROW2, c3[0][1] + GUT + c3[1][1], ROW_H,
          title=f"Driver scorecard (lowest first): {_F['high_risk_validated']} drivers below 70 on validated events vs {_F['high_risk_raw']} on raw alerts",
          subtitle="Pseudonymised driver keys; drivers with >= 1,000 miles in view; UNASSIGNED trips excluded",
          roles={"Values": [C("dim_driver", "driver_key", "Driver"), C("dim_driver", "depot_id", "Depot"), C("dim_driver", "employment_type", "Employment"),
                            C("dim_driver", "tenure_band", "Tenure"), Me("Driver Miles (scorecard)", "Miles"), Me("Driver Genuine Events", "Genuine events"),
                            Me("Driver Genuine per 1k mi", "Per 1k mi"), Me("Driver Safety Score", "Safety score"), Me("Driver Raw Alert Score", "Raw-alert score")]},
          sort=asc(Me("Driver Safety Score")), objects=gradient("Driver Safety Score", lo=VIOLET, hi=TINT_SKY), name="table_driver_scorecard"),
        V("clusteredColumnChart", c3[2][0], ROW2, c3[2][1], ROW_H,
          title=f"Agency drivers and new starters score lowest (agency {_F['score_by_employment']['Agency']} vs employed {_F['score_by_employment']['Employed']})",
          subtitle="Safety score by tenure band and employment type",
          roles={"Category": [C("dim_driver", "tenure_band", "Tenure")], "Series": [C("dim_driver", "employment_type", "Employment")],
                 "Y": [Me("Safety Score")]}, sort=asc(C("dim_driver", "tenure_band")), name="col_score_tenure"),
    ],
})

# 4 ---------------------------------------------------------------- Data quality & governance
c3 = cols(3)
fw = _F["completeness_by_fw"]
PAGES.append({
    "name": "p4_data_quality", "display": "Data Quality & Governance",
    "visuals": header("Data Quality & Governance",
                      "Is the telematics data complete, timely and lawful to use? GPS gaps, device health, duplicates, late data and privacy controls")
    + slicer_row()
    + kpi_band([
        ("Data quality score", "Data Quality Score", None),
        ("GPS completeness", "GPS Completeness %", "Completeness Target Label"),
        ("GPS gap hours", "GPS Gap Hours", None),
        ("Duplicate records", "Duplicate Record %", None),
        ("Devices with issues", "Devices with Issues", None),
        ("Pseudonymised drivers", "Pseudonymised Driver Coverage %", "Privacy Label"),
    ])
    + [
        V("lineChart", c3[0][0], ROW1, c3[0][1], ROW_H,
          title=f"Firmware 41.2 devices lose ~3x more GPS data ({pct(fw['41.2'], 1)} vs {pct(fw['43.1'], 1)} complete)",
          subtitle="GPS completeness by firmware branch; the May-Jul 2026 upgrade campaign moved most devices to 43.1",
          roles={"Category": MONTH, "Series": [C("fact_trip_daily", "firmware_version", "Firmware")], "Y": [Me("GPS Completeness %")]},
          name="line_completeness_fw"),
        V("columnChart", c3[1][0], ROW1, c3[1][1], ROW_H,
          title="Data-quality issues by type",
          subtitle="Issues raised by automated checks and the device issue log, per month",
          roles={"Category": MONTH, "Series": [C("fact_dq_issue", "issue_type", "Issue")], "Y": [Me("DQ Issues")]}, name="col_dq_issues"),
        V("clusteredBarChart", c3[2][0], ROW1, c3[2][1], ROW_H,
          title="Glasgow and Cardiff lose the most GPS data (weak cellular signal)",
          subtitle="GPS gap minutes per 100 driving hours, by depot",
          roles={"Category": [C("dim_depot", "depot_name", "Depot")], "Y": [Me("Gap Min per 100 Drive Hours", "Gap min / 100 h")]},
          sort=desc(Me("Gap Min per 100 Drive Hours")), labels=True, name="bar_gap_depot"),
        V("tableEx", c3[0][0], ROW2, c3[0][1], ROW_H,
          title="Device health worklist",
          subtitle="Devices with the most data-quality issues - book a check with the Geotab installer",
          roles={"Values": [C("dim_vehicle", "vehicle_id", "Vehicle"), C("dim_vehicle", "device_serial", "Device"),
                            C("dim_vehicle", "firmware_current", "Firmware"), Me("DQ Issues", "Issues"), Me("Device Offline Hours", "Offline h")]},
          sort=desc(Me("DQ Issues")), objects=gradient("DQ Issues", lo=TINT_LILAC, hi=VIOLET), name="table_device_health"),
        V("tableEx", c3[1][0], ROW2, c3[1][1] + GUT + c3[2][1], ROW_H,
          title="Privacy & governance control register (UK GDPR)",
          subtitle="Pseudonymisation, minimisation, private mode, role-based access, retention, DPIA, human review and audit trail",
          roles={"Values": [C("ref_privacy_controls", "control", "Control"), C("ref_privacy_controls", "description", "What it does"),
                            C("ref_privacy_controls", "status", "Status"), C("ref_privacy_controls", "evidence", "Evidence")]},
          sort=asc(C("ref_privacy_controls", "control")), name="table_privacy"),
    ],
})

# 5 ---------------------------------------------------------------- Vehicle health & operations
c3 = cols(3)
PAGES.append({
    "name": "p5_vehicle_health", "display": "Vehicle Health & Operations",
    "visuals": header("Vehicle Health & Operations",
                      "Engine fault codes (DTCs), statutory inspections (PMI, MOT, LOLER, tachograph), idling cost and utilisation by vehicle class")
    + slicer_row([(C("dim_dtc", "severity", "DTC severity"), "sync_dtc_sev")])
    + kpi_band([
        ("DTC events", "DTC Events", None),
        ("High/critical DTCs per 100 veh-yrs", "HC DTC per 100 Vehicle-Years", None),
        ("Overdue inspections", "Overdue Inspections", "Overdue Label"),
        ("Inspection compliance", "Inspection Compliance %", None),
        ("Idle fuel cost", "Idle Cost", "Idle Label"),
        ("Diesel MPG", "Diesel MPG", None),
    ])
    + [
        V("pivotTable", c3[0][0], ROW1, c3[0][1], ROW_H,
          title=f"Aftertreatment (DPF / SCR / AdBlue) is {pct(_F['aftertreatment_share'])} of fault codes",
          subtitle="DTC events by system and quarter; darker = more",
          roles={"Rows": [C("dim_dtc", "system", "System")], "Columns": [C("dim_date", "year_quarter", "Quarter")], "Values": [Me("DTC Events")]},
          objects=gradient("DTC Events"), name="matrix_dtc_system"),
        V("clusteredBarChart", c3[1][0], ROW1, c3[1][1], ROW_H,
          title=f"DPF faults run {_F['dpf_urban_ratio']:.1f}x higher on urban multi-drop vans",
          subtitle="DTC events by code (top codes first)",
          roles={"Category": [C("dim_dtc", "description", "Fault")], "Y": [Me("DTC Events")]},
          sort=desc(Me("DTC Events")), labels=True, name="bar_top_dtc"),
        V("hundredPercentStackedBarChart", c3[2][0], ROW1, c3[2][1], ROW_H,
          title="Inspection status by type (snapshot 31 Oct 2026)",
          subtitle="Share of vehicles overdue / due soon / OK for each statutory inspection",
          roles={"Category": [C("fact_maintenance", "inspection_type", "Inspection")], "Series": [C("fact_maintenance", "due_status", "Status")],
                 "Y": [Me("Inspection Items", "Items")]}, name="bar_inspection_status"),
        V("columnChart", c3[0][0], ROW2, c3[0][1], ROW_H,
          title=f"Idling costs peak in winter ({pct(_F['idle_cost_winter_share'])} of idle spend in Dec-Feb)",
          subtitle="Idle fuel cost per month by vehicle group (GBP, bunkered diesel ex-VAT)",
          roles={"Category": MONTH, "Series": [C("dim_vehicle", "class_group", "Group")], "Y": [Me("Idle Cost")]}, name="col_idle_cost"),
        V("clusteredBarChart", c3[1][0], ROW2, c3[1][1], ROW_H,
          title="Utilisation by vehicle class (working days)",
          subtitle="Active / in-service vehicle-days, Mon-Fri excluding bank holidays",
          roles={"Category": [C("dim_vehicle", "vehicle_class", "Class")], "Y": [Me("Utilisation %")]},
          sort=asc(C("dim_vehicle", "vehicle_class")), labels=True, name="bar_util_class"),
        V("clusteredBarChart", c3[2][0], ROW2, c3[2][1], ROW_H,
          title="Overdue inspections by depot",
          subtitle="Items past due date at the snapshot (any inspection type)",
          roles={"Category": [C("dim_depot", "depot_name", "Depot")], "Y": [Me("Overdue Inspections (non-zero)", "Overdue")]},
          sort=desc(Me("Overdue Inspections (non-zero)")), labels=True, name="bar_overdue_depot"),
    ],
})
