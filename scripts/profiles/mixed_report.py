"""Power BI page definitions for the "mixed" profile (Option C - Aldermoor Field Services).

Six pages built with the shared layout kit (scripts/bi/report_kit.py); narratives quote reports/findings.json.
SYNTHETIC DATA - Aldermoor Field Services is a fictional company.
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
    "visuals": header("Aldermoor Field Services | Mixed Fleet Telematics at a Glance",
                      f"{_F['fleet_latest']:,}-vehicle mixed fleet (company & pool cars, vans, HGVs), 12 Midlands depots, Apr-2024 to Mar-2026 - safety, alert load, EV mix and the PAR-25 rule change")
    + slicer_row()
    + kpi_band([
        ("Fleet in service (latest day)", "Fleet Size (latest day)", None),
        ("Utilisation (working days)", "Utilisation %", "Utilisation Target Label"),
        ("Battery-electric share of fleet", "EV Share of Fleet %", "EV Label"),
        ("Fleet safety score (validated)", "Safety Score", "Safety Target Label"),
        ("Alerts per day", "Alerts per Day", "Volume Change Label"),
        ("False-positive rate", "FP Rate %", "FP Change Label"),
    ])
    + [
        V("columnChart", c3[0][0], ROW1, wide, ROW_H,
          title=f"PAR-25 cut alert volume by {abs(_F['alert_volume_change']) * 100:.0f}% while genuine breaches rose to ~{Fq['genuine_per_day']:.0f} a day",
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
        V("columnChart", c3[0][0], ROW2, c3[0][1], ROW_H,
          title=f"Fleet mix: {pct(_F['ev_share_cars'])} of cars and {pct(_F['ev_share_vans'])} of vans are battery-electric; HGVs all diesel",
          subtitle="Vehicles in service on the last day in view, by vehicle group and fuel type",
          roles={"Category": [C("dim_vehicle", "class_group", "Vehicle group")], "Series": [C("dim_vehicle", "fuel_type", "Fuel")],
                 "Y": [Me("Fleet Size (latest day)", "Vehicles")]}, name="col_fleet_mix"),
        V("clusteredBarChart", c3[1][0], ROW2, c3[1][1], ROW_H,
          title="Safety score by depot (validated breaches only)",
          subtitle="100 - 12 x weighted genuine events per 1,000 miles; target 85",
          roles={"Category": [C("dim_depot", "depot_name", "Depot")], "Y": [Me("Safety Score")]},
          sort=asc(Me("Safety Score")), labels=True, name="bar_safety_depot"),
    ]
    + story(c3[2][0], ROW2, c3[2][1], ROW_H, [
        ("WHAT CHANGED", f"Policy-aware rule set PAR-25 (fleet-wide 1 Sep 2025) took the false-positive rate from {pct(Fp['fp_rate'])} to {pct(Fq['fp_rate'])} "
                         f"and alerts from {Fp['alerts_per_day']:.0f} to {Fq['alerts_per_day']:.0f} a day."),
        ("WHY IT MATTERS", f"Genuine detection rose to {pct(_F['genuine_retained'])} of the old daily rate (vehicle-class speed limits now caught) and ~{_F['hours_saved_month']:.0f} analyst hours "
                           f"a month ({_F['fte_released']:.1f} FTE) were released from reviewing noise."),
        ("ACTION", f"Add weekend triage cover (weekend SLA {pct(_F['post_sla_weekend'])}), exempt welfare-van site power from idling, "
                   f"and review pool-car use ({_F['pool_cars_with_private_use']} of {_F['pool_cars']} pool cars show private journeys)."),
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
          title="Where alerts are raised: depot yards, stale speed-map segments and rural lanes stand out",
          subtitle="Locations plotted by longitude / latitude; bubble = alerts; colour = FP rate (darker = noisier). Click a bubble to filter.",
          roles={"Category": [C("dim_location", "location_name", "Location")], "X": [Me("Location Longitude", "Longitude")],
                 "Y": [Me("Location Latitude", "Latitude")], "Size": [Me("Alerts Raised")]},
          objects=gradient("FP Rate %", lo=PALE_BLUE, hi=PLUM, prop="fill", container="dataPoint"),
          axis=((-3.45, -0.6), (51.75, 53.35)), no_legend=True, name="map_alert_locations"),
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
          title=f"Backlog peaked at {_F['peak_backlog']:,} alerts in the winter freeze ({_F['peak_backlog_date']}) and cleared after PAR-25",
          subtitle="Line: alerts awaiting triage at period end | Columns: reviews that breached SLA",
          roles={"Category": WEEK, "Y": [Me("SLA Breaches")], "Y2": [Me("Backlog (end of period)", "Backlog")]}, name="combo_backlog"),
        V("clusteredColumnChart", c3[1][0], ROW2, c3[1][1], ROW_H,
          title=f"24/7 fleet, weekday triage: weekend SLA {pct(_F['post_sla_weekend'])} vs weekday {pct(_F['post_sla_weekday'])} after PAR-25",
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
    "visuals": header("False Positives & Rule Tuning (PAR-25)",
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
          title=f"Private-use and drivers'-hours alerts were {pct(_F['prv_fp_pre'])} and {pct(_F['dhr_fp_pre'])} noise before PAR-25",
          subtitle="FP rate by rule: lavender = before (v1.0), plum = after (v2.0)",
          roles={"Category": [C("dim_rule", "rule_label", "Rule")], "Y": [Me("FP Rate Pre", "Before (v1.0)"), Me("FP Rate Post", "After (v2.0)")]},
          sort=desc(Me("FP Rate Pre")), name="bar_fp_by_rule"),
        V("pivotTable", c3[1][0], ROW1, c3[1][1], ROW_H,
          title="FP rate heatmap: depot x rule",
          subtitle="Darker = noisier; use with the Rule period slicer on the previous pages",
          roles={"Rows": [C("dim_depot", "depot_name", "Depot")], "Columns": [C("dim_rule", "rule_id", "Rule")], "Values": [Me("FP Rate %")]},
          objects=gradient("FP Rate %", lo=TINT_LILAC, hi=VIOLET), name="matrix_fp_depot_rule"),
        V("clusteredBarChart", c3[2][0], ROW1, c3[2][1], ROW_H,
          title=f"Top noise: company-car private use alone was {pct(_F['ccar_private_share_of_fp_pre'])} of pre-change false positives",
          subtitle="False positives by root cause tagged at triage (click a bar to filter the page)",
          roles={"Category": [C("fact_exception", "noise_source", "Noise source")], "Y": [Me("False Positives (noise)", "False positives")]},
          sort=desc(Me("False Positives (noise)")), labels=True, name="bar_noise_sources"),
        V("lineChart", c4[0][0], ROW2, c4[0][1], ROW_H,
          title=f"Warwick & Nottingham proved PAR-25 three months early ({pct(_F['pilot_fp_pilot_depots'])} vs {pct(_F['pilot_fp_other_depots'])})",
          subtitle="Monthly FP rate: pilot depots (Warwick, Nottingham, from 2 Jun 2025) vs the rest",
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
          subtitle="Pilot CHG-3107 (WAR, NOT) then fleet-wide CHG-3152",
          roles={"Values": [C("dim_rule_version", "rule_id", "Rule"), C("dim_rule_version", "version", "Version"),
                            C("dim_rule_version", "scope", "Scope"), C("dim_rule_version", "threshold", "Threshold"),
                            C("dim_rule_version", "change_ticket", "Ticket")]},
          sort=asc(C("dim_rule_version", "rule_id")), name="table_rule_versions"),
    ],
})

# 3 ---------------------------------------------------------------- Driver safety
_g = _F["genuine_per_1k_mi_by_group"]
c3 = cols(3)
PAGES.append({
    "name": "p3_driver_safety", "display": "Driver Safety",
    "visuals": header("Driver Safety Scorecards",
                      "Validated (analyst-confirmed) events per 1,000 miles - class speed limits, harsh driving, seatbelt, HGV drivers' hours; drivers are pseudonymised")
    + slicer_row([(C("dim_driver", "employment_type", "Employment"), "sync_employment")])
    + kpi_band([
        ("Fleet safety score", "Safety Score", "Safety Target Label"),
        ("Genuine events / 1k mi", "Genuine per 1k mi", None),
        ("Speeding / 1k mi", "Speeding per 1k mi", None),
        ("Harsh braking / 1k mi", "Harsh Braking per 1k mi", None),
        ("Drivers' hours / 1k HGV-days", "DHR Infringements per 1k HGV-Days", "DHR Label"),
        ("High-risk drivers (score < 70)", "High-Risk Drivers (validated)", "Misflag Label"),
    ])
    + [
        V("lineChart", c3[0][0], ROW1, c3[0][1], ROW_H,
          title="Validated safety events per 1,000 miles by type",
          subtitle="Genuine breaches only - unaffected by the rule change noise",
          roles={"Category": MONTH, "Y": [Me("Speeding per 1k mi", "Speeding"), Me("Harsh Braking per 1k mi", "Harsh braking"),
                                         Me("Harsh Acceleration per 1k mi", "Harsh acceleration"), Me("Private Use per 1k mi", "Private use"),
                                         Me("Seatbelt per 1k mi", "Seatbelt")]}, name="line_events_type"),
        V("pivotTable", c3[1][0], ROW1, c3[1][1], ROW_H,
          title="Depot scorecard",
          subtitle="Darker safety score = better; compare speeding, seatbelt and drivers' hours",
          roles={"Rows": [C("dim_depot", "depot_name", "Depot")],
                 "Values": [Me("Safety Score", "Score"), Me("Genuine per 1k mi", "Events/1k mi"), Me("Speeding per 1k mi", "Speeding"),
                            Me("Seatbelt per 1k mi", "Seatbelt"), Me("Drivers Hours per 1k mi", "Drivers' hours")]},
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
          title=f"Car drivers log the most validated events per mile (car {_g['Car']:.1f}, van {_g['LCV']:.1f}, HGV {_g['HGV']:.1f} per 1k mi)",
          subtitle="Genuine (analyst-confirmed) events per 1,000 miles by vehicle class",
          roles={"Category": [C("dim_vehicle", "vehicle_class", "Class")], "Y": [Me("Genuine per 1k mi", "Events / 1k mi")]},
          sort=desc(Me("Genuine per 1k mi")), labels=True, name="col_events_class"),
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
          title=f"Firmware 38.6 devices lose ~3x more GPS data ({pct(fw['38.6'], 1)} vs {pct(fw['42.4'], 1)} complete)",
          subtitle="GPS completeness by firmware branch; the Oct-Nov 2025 upgrade campaign moved most devices to 42.4",
          roles={"Category": MONTH, "Series": [C("fact_trip_daily", "firmware_version", "Firmware")], "Y": [Me("GPS Completeness %")]},
          name="line_completeness_fw"),
        V("columnChart", c3[1][0], ROW1, c3[1][1], ROW_H,
          title="Data-quality issues by type",
          subtitle="Issues raised by automated checks and the device issue log, per month",
          roles={"Category": MONTH, "Series": [C("fact_dq_issue", "issue_type", "Issue")], "Y": [Me("DQ Issues")]}, name="col_dq_issues"),
        V("clusteredBarChart", c3[2][0], ROW1, c3[2][1], ROW_H,
          title="Hereford, Wrexham and Shrewsbury lose the most GPS data (rural Welsh-border signal)",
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
          subtitle="Pseudonymisation, minimisation, company-car private mode, role-based access, retention, DPIA, human review, audit trail, third-party feeds",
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
                      "Fault codes (DTCs), statutory inspections (DVSA, PMI, tacho, LOLER, PSSR), EV charging, company-car tax (BIK / Class 1A) and private mileage")
    + slicer_row([(C("dim_dtc", "severity", "DTC severity"), "sync_dtc_sev")])
    + kpi_band([
        ("DTC events", "DTC Events", None),
        ("Company-car private miles", "Company-Car Private Share %", "Private Use Label"),
        ("Overdue inspections", "Overdue Inspections", "Overdue Label"),
        ("EV charging pence / mile", "EV Pence per Mile", "EV Cost Label"),
        ("Class 1A NIC (company cars)", "Class 1A NIC (annual)", "BIK Label"),
        ("PHEV real-world MPG", "PHEV Real-World MPG", None),
    ])
    + [
        V("pivotTable", c3[0][0], ROW1, c3[0][1], ROW_H,
          title=f"Aftertreatment (DPF / SCR / AdBlue) is {pct(_F['aftertreatment_share'])} of fault codes",
          subtitle="DTC events by system and quarter; darker = more",
          roles={"Rows": [C("dim_dtc", "system", "System")], "Columns": [C("dim_date", "year_quarter", "Quarter")], "Values": [Me("DTC Events")]},
          objects=gradient("DTC Events"), name="matrix_dtc_system"),
        V("clusteredBarChart", c3[1][0], ROW1, c3[1][1], ROW_H,
          title=f"EV faults are {pct(_F['ev_dtc_share'])} of codes; PTO / body faults {pct(_F['pto_fault_share_hgv'])} of HGV codes",
          subtitle="DTC events by code (top codes first)",
          roles={"Category": [C("dim_dtc", "description", "Fault")], "Y": [Me("DTC Events")]},
          sort=desc(Me("DTC Events")), labels=True, name="bar_top_dtc"),
        V("hundredPercentStackedBarChart", c3[2][0], ROW1, c3[2][1], ROW_H,
          title="Inspection status by type (snapshot 31 Mar 2026)",
          subtitle="Share of vehicles overdue / due soon / OK for each statutory inspection",
          roles={"Category": [C("fact_maintenance", "inspection_type", "Inspection")], "Series": [C("fact_maintenance", "due_status", "Status")],
                 "Y": [Me("Inspection Items", "Items")]}, name="bar_inspection_status"),
        V("columnChart", c3[0][0], ROW2, c3[0][1], ROW_H,
          title=f"Public charging is {pct(_F['charge_mix']['Public'])} of kWh but {pct(_F['public_share_of_charge_cost'])} of charging spend",
          subtitle="kWh charged per month by location: home (reimbursed 8.5p), depot (24.5p), public rapid (69p) - ex-VAT, illustrative",
          roles={"Category": MONTH, "Y": [Me("Charge Home kWh", "Home"), Me("Charge Depot kWh", "Depot"), Me("Charge Public kWh", "Public")]},
          name="col_charging_mix"),
        V("clusteredBarChart", c3[1][0], ROW2, c3[1][1], ROW_H,
          title=f"Utilisation by vehicle class: pool cars only {pct(_F['pool_utilisation'])} of working days",
          subtitle="Active / in-service vehicle-days, Mon-Fri excluding bank holidays",
          roles={"Category": [C("dim_vehicle", "vehicle_class", "Class")], "Y": [Me("Utilisation %")]},
          sort=asc(C("dim_vehicle", "vehicle_class")), labels=True, name="bar_util_class"),
        V("clusteredBarChart", c3[2][0], ROW2, c3[2][1], ROW_H,
          title=f"Class 1A NIC per company car: petrol \u00a3{_F['avg_class1a_by_fuel']['Petrol']:,.0f} vs BEV \u00a3{_F['avg_class1a_by_fuel']['BEV']:,.0f} a year",
          subtitle="Employer NIC (15%) on the benefit in kind, active company cars at 31 Mar 2026 (HMRC 2025/26 rates, illustrative)",
          roles={"Category": [C("dim_vehicle", "fuel_type", "Fuel")], "Y": [Me("Avg Class 1A per Company Car", "Class 1A per car")]},
          sort=desc(Me("Avg Class 1A per Company Car")), labels=True, name="bar_class1a_fuel"),
    ],
})
