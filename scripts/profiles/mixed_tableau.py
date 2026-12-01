"""Tableau sheet catalogue, dashboard narratives and fixed colours for the "mixed" profile (Option C - Aldermoor Field Services).

Imported by scripts/bi/build_tableau.py (shared builder). build_sheets(D, K) receives the data sources D and the builder
module K (for the Sheet class). Extra data sources (fleet mix / EV charging / company-car tax) are declared in EXTRA_CALCS
and produced by tableau_extra() in profiles/mixed.py.  SYNTHETIC DATA - Aldermoor Field Services is a fictional company.
"""
import json
import os

from palette import (PLUM, SKY, PALE_BLUE, LAVENDER, VIOLET, TINT_LAVENDER, TINT_LILAC, TINT_SKY,  # noqa: F401
                     PAGE_BG, CARD_BG, BORDER, TEXT, MUTED, GREY_BAR, WHITE)

_F = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "reports", "findings.json")))
DASH_TITLE = "Aldermoor Mixed Fleet Telematics"
PALETTE_NAME = "Aldermoor Categorical"
PALETTE_PREFIX = "Aldermoor"
FOOTER = __import__("config").P["tableau_footer"]
PRE, POST = "Pre-change (v1.0)", "Post-change (v2.0)"
CC = "Company car - private use permitted (BIK)"
POOL = "Pool car - business use only"

PCT = "p0.0%"
GBP = 'c"£"#,##0;-"£"#,##0'
N0 = "n#,##0;-#,##0"
N1 = "n#,##0.0;-#,##0.0"
LATEST = "{FIXED : MAX([Month])}"

EXTRA_CALCS = {
    "tb_fleet_mix_monthly": [
        ("Vehicles in Service (latest)", f"SUM(IF [Month] = {LATEST} THEN [Mix Vehicles Last Day] END)", N0),
        ("EV Share of Fleet %", f"SUM(IF [Month] = {LATEST} THEN [Ev Vehicles Last Day] END) / [Vehicles in Service (latest)]", PCT),
        ("EV Share of Miles %", "SUM([Ev Miles]) / SUM([Mix Miles])", PCT),
        ("Private Mile Share %", "SUM([Private Miles]) / SUM([Mix Miles])", PCT),
        ("Company-Car Private Share %", f"SUM(IF [Usage Policy] = \"{CC}\" THEN [Private Miles] END) / SUM(IF [Usage Policy] = \"{CC}\" THEN [Mix Miles] END)", PCT),
        ("EV Pence per Mile", "SUM([Ev Charge Cost Gbp]) / SUM([Ev Miles]) * 100", N1),
        ("Diesel Van Pence per Mile", "SUM([Diesel Van Fuel Cost Gbp]) / SUM([Diesel Van Miles]) * 100", N1),
        ("PHEV Real-World MPG", "SUM([Phev Miles]) / (SUM([Phev Litres]) / 4.54609)", N1),
        ("DHR Infringements per 1k HGV-Days", "SUM([Dhr Infringements]) / SUM([Hgv Active Days]) * 1000", N1),
        ("DHR Alerts per 1k HGV-Days", "SUM([Dhr Alerts]) / SUM([Hgv Active Days]) * 1000", N1),
        ("Group Utilisation %", "SUM([Mix Working Active Days]) / SUM([Mix Working Vehicle Days])", PCT),
        ("Pool Car Utilisation %", f"SUM(IF [Usage Policy] = \"{POOL}\" THEN [Mix Working Active Days] END) / "
                                   f"SUM(IF [Usage Policy] = \"{POOL}\" THEN [Mix Working Vehicle Days] END)", PCT),
        ("Missed Charges", "SUM([Missed Charge Events])", N0),
        ("Charging Cost (mix)", "SUM([Charge Cost Gbp])", GBP),
    ],
    "tb_charging_long": [
        ("Charging kWh", "SUM([Charge Kwh])", N0),
        ("Charging Spend", "SUM([Charge Spend Gbp])", GBP),
    ],
    "tb_company_cars": [
        ("Company Car Count", "SUM([Company Cars])", N0),
        ("Class 1A NIC (annual)", "SUM([Class1a Nic Gbp])", GBP),
        ("Class 1A per Car", "SUM([Class1a Nic Gbp]) / SUM([Taxed Company Cars])", GBP),
        ("BIK Value (annual)", "SUM([Bik Value Gbp])", GBP),
    ],
}
EXTRA_CAPTIONS = {"tb_fleet_mix_monthly": "Fleet mix, EV & private use (monthly)", "tb_charging_long": "EV charging by location (long)",
                  "tb_company_cars": "Company cars & BIK (snapshot)"}
EXTRA_MONTH_TABLES = ["tb_fleet_mix_monthly", "tb_charging_long"]
EXTRA_SNAPSHOT_TABLES = ()


def pct(x, d=0):
    return f"{x * 100:.{d}f}%"


# ============================================================ sheet catalogue
def build_sheets(D, K):
    Sheet = K.Sheet
    S = []

    def add(dash, *a, **k):
        sh = Sheet(*a, **k)
        sh.dash = dash
        sh.filters = []
        S.append(sh)
        return sh

    def ban(dash, name, ds, calc, label):
        sh = add(dash, name, D[ds], text=calc, mark="Text", ban=label, title=label)
        sh.kind = "ban"
        return sh

    YQ = ["yr:Month", "qr:Month"]
    M = "q:Month"
    g = _F["genuine_per_1k_mi_by_group"]

    # ---- Executive overview
    e = "Executive Overview"
    ban(e, "EX BAN Fleet", "tb_trips_monthly", "Fleet in Service (latest day)", "Vehicles in service")
    ban(e, "EX BAN Utilisation", "tb_trips_monthly", "Utilisation %", "Utilisation (working days)")
    ban(e, "EX BAN EV Share", "tb_fleet_mix_monthly", "EV Share of Fleet %", "Battery-electric share of fleet")
    ban(e, "EX BAN Safety", "tb_safety_monthly", "Safety Score", "Safety score (validated)")
    ban(e, "EX BAN Alerts per Day", "tb_alerts_monthly", "Alerts per Day", "Alerts per day")
    ban(e, "EX BAN FP Rate", "tb_alerts_monthly", "FP Rate %", "False-positive rate")
    add(e, "EX Alert Outcomes", D["tb_alerts_monthly"], rows=["Alerts Raised"], cols=[M], mark="Bar", color="d:Outcome",
        title=f"PAR-25 cut alerts by {abs(_F['alert_volume_change']) * 100:.0f}% while genuine breaches rose (alerts by outcome)")
    add(e, "EX FP Rate by Period", D["tb_alerts_monthly"], rows=["d:Rule Period"], cols=["FP Rate %"], mark="Bar", color="d:Rule Period",
        sort=("ASC", "avg:Rule Period Order", "d:Rule Period"), label=True, legend=False, tooltip=["Alerts per Day", "SLA Met %"],
        title=f"False-positive rate {pct(_F['pre']['fp_rate'])} -> {pct(_F['post']['fp_rate'])} after PAR-25")
    add(e, "EX Fleet Mix", D["tb_fleet_mix_monthly"], rows=["d:Vehicle Group"], cols=["Vehicles in Service (latest)"], mark="Bar",
        color="d:Fuel Type", legend=True, legend_w=0.3, tooltip=["EV Share of Fleet %"],
        title=f"Fleet mix: {pct(_F['ev_share_cars'])} of cars and {pct(_F['ev_share_vans'])} of vans are battery-electric")
    add(e, "EX Safety by Depot", D["tb_safety_monthly"], rows=["d:Depot"], cols=["Safety Score"], mark="Bar", color="Safety Score",
        sort=("ASC", "Safety Score", "d:Depot"), label=True, tooltip=["Genuine per 1k mi"],
        title="Safety score by depot (click a depot to filter)")

    # ---- Alert triage control room
    t = "Alert Triage Control Room"
    ban(t, "TR BAN Alerts", "tb_alerts_monthly", "Alerts Raised", "Alerts raised")
    ban(t, "TR BAN Backlog", "tb_queue_weekly", "Backlog (latest week)", "Open backlog (latest week)")
    ban(t, "TR BAN SLA", "tb_alerts_monthly", "SLA Met %", "Triage SLA met")
    ban(t, "TR BAN Hours", "tb_alerts_monthly", "Avg Hours to Triage", "Avg hours to triage")
    ban(t, "TR BAN Genuine per Day", "tb_alerts_monthly", "Genuine per Day", "Genuine breaches / day")
    ban(t, "TR BAN Escalated", "tb_alerts_monthly", "Escalated to LM", "Escalated to line manager")
    add(t, "TR Alert Map", D["tb_alert_locations"], rows=["avg:Latitude"], cols=["avg:Longitude"], mark="Circle",
        size="Alerts at Location", color="Location FP Rate %", lod=["d:Location"], tooltip=["Alerts at Location", "Location FP Rate %"],
        title="Where alerts are raised (size = alerts, darker = noisier)")
    add(t, "TR Queue by Rule", D["tb_alerts_monthly"], rows=["Alerts Raised"], cols=[M], mark="Bar", color="d:Rule",
        title="Alert queue by rule, monthly (click a rule to filter the page)")
    add(t, "TR Triage Funnel", D["tb_triage_funnel"], rows=["d:Stage"], cols=["Alerts at Stage"], mark="Bar", mark_color=PLUM,
        label=True, title="Triage funnel: raised -> escalated to line manager")
    add(t, "TR Backlog Trend", D["tb_queue_weekly"], rows=["Backlog (week end)"], cols=["q:Week"], mark="Area", mark_color=LAVENDER,
        tooltip=["SLA Breaches (weekly)"], title=f"Backlog peaked at {_F['peak_backlog']:,} ({_F['peak_backlog_date']}, winter freeze); cleared after PAR-25")
    add(t, "TR SLA by Day Raised", D["tb_sla_weekday"], rows=["SLA Met % (post-change)"], cols=["d:Day Raised"], mark="Bar",
        color="SLA Met % (post-change)", label=True,
        title=f"Post-change SLA: weekday {pct(_F['post_sla_weekday'])} vs weekend {pct(_F['post_sla_weekend'])} (24/7 fleet, weekday triage)")
    add(t, "TR Top Locations", D["tb_location_top"], rows=["d:Location"], cols=["Alerts (top locations)"], mark="Bar", color="d:Action",
        sort=("DESC", "Alerts (top locations)", "d:Location"), tooltip=["FP Rate (top locations)"], legend=True, legend_w=0.3,
        title="Top 12 locations: tune (violet) or investigate (sky)")

    # ---- False positives & rule tuning
    r = "False Positives & Rule Tuning"
    ban(r, "RT BAN FP Pre", "tb_alerts_monthly", "FP Rate Pre", "FP rate before (v1.0)")
    ban(r, "RT BAN FP Post", "tb_alerts_monthly", "FP Rate Post", "FP rate after (v2.0)")
    ban(r, "RT BAN Retained", "tb_alerts_monthly", "Genuine Retained %", "Genuine detection kept")
    ban(r, "RT BAN Hours Saved", "tb_alerts_monthly", "Analyst Hours Saved per Month", "Analyst hours saved / month")
    add(r, "RT FP by Rule", D["tb_alerts_monthly"], rows=["d:Rule"], cols=["FP Rate %"], mark="Circle", color="d:Rule Period",
        sort=("DESC", "FP Rate %", "d:Rule"), legend=True, legend_w=0.34,
        title="FP rate by rule: private use and drivers' hours were ~90%+ noise")
    add(r, "RT FP Heatmap", D["tb_alerts_monthly"], rows=["d:Depot"], cols=["d:Rule"], mark="Square", color="FP Rate %",
        tooltip=["Alerts Raised"], title="FP rate heatmap: depot x rule (click a cell to filter)")
    add(r, "RT Noise Sources", D["tb_alerts_monthly"], rows=["d:Noise Source"], cols=["False Positives (noise)"], mark="Bar",
        mark_color=VIOLET, nonnull=["False Positives (noise)"], sort=("DESC", "False Positives (noise)", "d:Noise Source"), top=10,
        title=f"Top noise: company-car private use alone was {pct(_F['ccar_private_share_of_fp_pre'])} of pre-change FPs")
    add(r, "RT Pilot Trend", D["tb_alerts_monthly"], rows=["FP Rate %"], cols=[M], mark="Line", color="d:Depot Group",
        legend=True, legend_w=0.34,
        title=f"Warwick & Nottingham pilot proved PAR-25 early ({pct(_F['pilot_fp_pilot_depots'])} vs {pct(_F['pilot_fp_other_depots'])})")
    add(r, "RT Replay Curve", D["tb_whatif_curve"], rows=["Alerts per Month at Threshold"], cols=["q:Threshold Pct"], mark="Area",
        color="d:Status", legend=True, legend_w=0.3, title="Replay: alerts / month at each threshold (% of live)")
    # what-if at fixed thresholds: pre-computed replay, no parameter (a slider-driven version never rendered in Tableau 2026.3)
    add(r, "RT What-if by Rule", D["tb_whatif_fixed"], rows=["d:Rule"], cols=["d:Threshold Label", "What-if Alerts / Month"], mark="Bar",
        color="d:Threshold Label", legend=True, legend_w=0.2, sort=("DESC", "What-if Alerts / Month", "d:Rule"),
        tooltip=["What-if FP Rate", "What-if Genuine Capture", "What-if vs Live"],
        title="What-if: alerts / month by rule at 80% / 100% / 120% of live thresholds")
    add(r, "RT What-if Summary", D["tb_whatif_summary"], rows=["d:Threshold Label"], cols=["d:Metric"], mark="Text", text="d:Value Text",
        title="What-if summary, whole fleet (0.8x = 80% of live threshold)")

    # ---- Driver safety
    s = "Driver Safety"
    ban(s, "DS BAN Score", "tb_safety_monthly", "Safety Score", "Fleet safety score")
    ban(s, "DS BAN Genuine", "tb_safety_monthly", "Genuine per 1k mi", "Genuine events / 1k mi")
    ban(s, "DS BAN Speeding", "tb_safety_monthly", "Speeding per 1k mi", "Speeding / 1k mi")
    ban(s, "DS BAN Drivers Hours", "tb_fleet_mix_monthly", "DHR Infringements per 1k HGV-Days", "Drivers' hours / 1k HGV-days")
    ban(s, "DS BAN High Risk", "tb_driver_scorecard", "High-Risk Drivers (validated)", "High-risk drivers (validated)")
    ban(s, "DS BAN High Risk Raw", "tb_driver_scorecard", "High-Risk Drivers (raw alerts)", "High-risk if raw alerts used")
    add(s, "DS Events by Type", D["tb_safety_events_long"], rows=["Events per 1k mi"], cols=YQ, mark="Line", color="d:Event Type",
        legend=True, legend_w=0.3, title="Validated events per 1,000 miles by type (+ to drill)")
    add(s, "DS Depot x Event Heatmap", D["tb_safety_events_long"], rows=["d:Depot"], cols=["d:Event Type"], mark="Square",
        color="Events per 1k mi", title="Depot x event type (click a depot to filter)")
    add(s, "DS Validated vs Raw", D["tb_score_basis"], rows=["d:Depot"], cols=["Score (basis)"], mark="Circle", color="d:Score Basis",
        sort=("ASC", "Score (basis)", "d:Depot"), legend=True, legend_w=0.34,
        title=f"Raw alerts understate safety by ~{_F['fleet_safety_score'] - _F['fleet_raw_score']:.0f} points")
    add(s, "DS Risk Bands by Depot", D["tb_driver_scorecard"], rows=["d:Depot"], cols=["Drivers Scored"], mark="Bar", color="d:Risk Band",
        sort=("DESC", "Drivers Scored", "d:Depot"), legend=True, legend_w=0.3, title="Drivers by validated risk band")
    add(s, "DS Lowest Drivers", D["tb_driver_bottom"], rows=["d:Driver Label"], cols=["Bottom Driver Score"], mark="Bar",
        color="d:Employment", legend=True, legend_w=0.22, tooltip=["Miles Scored (bottom)"],
        sort=("ASC", "Bottom Driver Score", "d:Driver Label"), label=True, title="Lowest 12 drivers (pseudonymised IDs, >= 1,000 mi)")
    add(s, "DS Score by Vehicle Class", D["tb_safety_monthly"], rows=["d:Vehicle Class"], cols=["Safety Score"], mark="Bar",
        color="Safety Score", sort=("ASC", "Safety Score", "d:Vehicle Class"), label=True, tooltip=["Genuine per 1k mi"],
        title=f"Cars log the most validated events per mile (car {g['Car']:.1f}, van {g['LCV']:.1f}, HGV {g['HGV']:.1f} / 1k mi)")

    # ---- Data quality & governance
    q = "Data Quality & Governance"
    ban(q, "DQ BAN Score", "tb_trips_monthly", "Data Quality Score", "Data quality score")
    ban(q, "DQ BAN Completeness", "tb_trips_monthly", "GPS Completeness %", "GPS completeness")
    ban(q, "DQ BAN Gap Hours", "tb_trips_monthly", "GPS Gap Hours", "GPS gap hours")
    ban(q, "DQ BAN Duplicates", "tb_trips_monthly", "Duplicate Record %", "Duplicate records")
    ban(q, "DQ BAN Unassigned", "tb_trips_monthly", "Unassigned Driver %", "Unassigned driver days")
    ban(q, "DQ BAN Issues", "tb_dq_monthly", "DQ Issues", "DQ issues logged")
    fw = _F["completeness_by_fw"]
    add(q, "DQ Completeness by Firmware", D["tb_trips_monthly"], rows=["GPS Completeness %"], cols=[M], mark="Line", color="d:Firmware",
        legend=True, legend_w=0.25, title=f"Firmware 38.6 loses ~3x more GPS ({pct(fw['38.6'], 1)} vs {pct(fw['42.4'], 1)})")
    add(q, "DQ Issues by Type", D["tb_dq_monthly"], rows=["DQ Issues"], cols=YQ, mark="Bar", color="d:Issue Type",
        legend=True, legend_w=0.38, title="Data-quality issues by type (+ to drill)")
    add(q, "DQ Gap by Depot", D["tb_trips_monthly"], rows=["d:Depot"], cols=["Gap Min per 100 Drive Hours"], mark="Bar",
        color="Gap Min per 100 Drive Hours", sort=("DESC", "Gap Min per 100 Drive Hours", "d:Depot"), label=True,
        title="GPS gap min / 100 drive h: rural Welsh-border depots worst")
    add(q, "DQ Device Worklist", D["tb_device_top"], rows=["d:Device"], cols=["Issues per Device"], mark="Bar",
        color="d:Device Firmware", legend=True, legend_w=0.18,
        sort=("DESC", "Issues per Device", "d:Device"), label=True, tooltip=["Offline Hours (device)"],
        title="Top 12 devices for an installer check (colour = firmware)")
    add(q, "DQ Privacy Register", D["tb_privacy_controls"], rows=["d:Control", "d:Control Status"], mark="Text", text="d:Evidence",
        title="UK GDPR controls (incl. company-car private mode)")

    # ---- Vehicle health & operations (fleet mix, EV charging, company-car tax)
    v = "Vehicle Health & Operations"
    ban(v, "VH BAN DTC", "tb_fleet_health_monthly", "DTC Events", "DTC events")
    ban(v, "VH BAN Overdue", "tb_maintenance", "Overdue Inspections", "Overdue inspections")
    ban(v, "VH BAN EV ppm", "tb_fleet_mix_monthly", "EV Pence per Mile", "EV charging pence / mile")
    ban(v, "VH BAN PHEV MPG", "tb_fleet_mix_monthly", "PHEV Real-World MPG", "PHEV real-world MPG")
    ban(v, "VH BAN Class 1A", "tb_company_cars", "Class 1A NIC (annual)", "Class 1A NIC (company cars)")
    ban(v, "VH BAN Private Share", "tb_fleet_mix_monthly", "Company-Car Private Share %", "Company-car private miles")
    add(v, "VH DTC Heatmap", D["tb_dtc_monthly"], rows=["d:System"], cols=["d:Quarter"], mark="Square", color="DTC Count",
        title=f"DTCs by system and quarter (aftertreatment {pct(_F['aftertreatment_share'])}; + drills to code)")
    add(v, "VH Top Faults", D["tb_dtc_monthly"], rows=["d:Fault"], cols=["DTC Count"], mark="Bar", mark_color=PLUM,
        sort=("DESC", "DTC Count", "d:Fault"), top=12, title=f"Top 12 fault codes (EV faults {pct(_F['ev_dtc_share'])})")
    add(v, "VH Inspection Status", D["tb_maintenance"], rows=["d:Inspection Type"], cols=["Inspection Items (sum)"], mark="Bar",
        color="d:Due Status", legend=True, legend_w=0.3, title="Inspection status by type (snapshot 31 Mar 2026)")
    add(v, "VH Charging Mix", D["tb_charging_long"], rows=["Charging kWh"], cols=YQ, mark="Bar", color="d:Charge Location", legend=True,
        legend_w=0.2, tooltip=["Charging Spend"],
        title=f"Public charging: {pct(_F['charge_mix']['Public'])} of kWh but {pct(_F['public_share_of_charge_cost'])} of spend")
    add(v, "VH Class 1A by Fuel", D["tb_company_cars"], rows=["d:Fuel Type"], cols=["Class 1A per Car"], mark="Bar", color="d:Fuel Type",
        sort=("DESC", "Class 1A per Car", "d:Fuel Type"), label=True, legend=False, tooltip=["Company Car Count"],
        title=f"Class 1A NIC per company car: petrol \u00a3{_F['avg_class1a_by_fuel']['Petrol']:,.0f} vs BEV \u00a3{_F['avg_class1a_by_fuel']['BEV']:,.0f}")
    add(v, "VH Utilisation by Class", D["tb_fleet_mix_monthly"], rows=["d:Vehicle Class"], cols=["Group Utilisation %"], mark="Bar",
        color="d:Vehicle Group", label=True, legend=True, legend_w=0.18,
        title=f"Utilisation by class: pool cars only {pct(_F['pool_utilisation'])} (click to filter)")
    for sh in S:
        if not hasattr(sh, "kind"):
            sh.kind = "chart"
    return S


NARRATIVE = {
    "Executive Overview": [
        ("WHAT CHANGED", f"PAR-25 policy-aware rules (fleet-wide 1 Sep 2025) took the false-positive rate from {pct(_F['pre']['fp_rate'])} to "
                         f"{pct(_F['post']['fp_rate'])} and alerts from {_F['pre']['alerts_per_day']:.0f} to {_F['post']['alerts_per_day']:.0f} a day."),
        ("WHY IT MATTERS", f"Genuine detection rose to {pct(_F['genuine_retained'])} of the old daily rate (class speed limits now caught) and "
                           f"~{_F['hours_saved_month']:.0f} analyst hours a month ({_F['fte_released']:.1f} FTE) were released."),
        ("ACTION", f"Weekend triage cover (weekend SLA {pct(_F['post_sla_weekend'])}), a welfare-van idle exemption, and a pool-car "
                   f"policy check ({_F['pool_cars_with_private_use']} of {_F['pool_cars']} pool cars show private use)."),
    ],
}
SUBTITLE = {
    "Executive Overview": f"{_F['fleet_latest']:,}-vehicle mixed fleet (cars, vans, HGVs), Midlands, Apr-2024 to Mar-2026 - safety, alert load and EV mix",
    "Alert Triage Control Room": "Daily Geotab exception queue: where alerts are raised, triage flow, SLA and backlog",
    "False Positives & Rule Tuning": "Noise by rule, depot and cause; the PAR-25 change and a threshold what-if replay",
    "Driver Safety": "Validated safety and drivers' hours events; drivers are pseudonymised (DRV- keys)",
    "Data Quality & Governance": "GPS completeness, device health, duplicates, driver ID and UK GDPR controls",
    "Vehicle Health & Operations": "Fault codes, statutory inspections, EV charging, company-car tax and utilisation",
}
DASH_ORDER = list(SUBTITLE)
PARAM_DASH = set()   # no parameter controls (what-if uses fixed thresholds)

DRILL_PATHS = {
    "tb_dtc_monthly": [("System > Fault", ["System", "Fault"])],
    "tb_alerts_monthly": [("Rule Category > Rule", ["Rule Category", "Rule"]), ("Depot Group > Depot", ["Depot Group", "Depot"])],
    "tb_fleet_mix_monthly": [("Vehicle Group > Vehicle Class", ["Vehicle Group", "Vehicle Class"])],
}
QUICK_FILTERS = [("Month", "q:Month", "range"), ("Depot", "d:Depot", "list"), ("Vehicle Class", "d:Vehicle Class", "list"),
                 ("Rule", "d:Rule", "list")]
FILTER_ACTIONS = [
    ("Executive Overview", "EX Safety by Depot", "Depot"),
    ("Alert Triage Control Room", "TR Queue by Rule", "Rule"),
    ("False Positives & Rule Tuning", "RT FP Heatmap", "Depot"),
    ("False Positives & Rule Tuning", "RT FP Heatmap", "Rule"),
    ("Driver Safety", "DS Depot x Event Heatmap", "Depot"),
    ("Data Quality & Governance", "DQ Gap by Depot", "Depot"),
    ("Vehicle Health & Operations", "VH Utilisation by Class", "Vehicle Class"),
    ("Vehicle Health & Operations", "VH DTC Heatmap", "System"),
]

DASH_COLS = {"False Positives & Rule Tuning": 4}   # 4 + 3 charts: replay curve, what-if by rule and what-if summary on row 2
FIXED_COLOURS = {
    "Rule Period": {"Pre-change (v1.0)": LAVENDER, "Pilot window": PALE_BLUE, "Post-change (v2.0)": PLUM},
    "Outcome": {"Genuine - escalated": PLUM, "Genuine - logged": VIOLET, "False positive": LAVENDER, "Auto-closed": PALE_BLUE, "Open": SKY},
    "Depot Group": {"Pilot depots (WAR, NOT)": PLUM, "Other depots": SKY},
    "Status": {"Genuine": PLUM, "False positive": LAVENDER},
    "Action": {"Tune rule (noise)": VIOLET, "Investigate (genuine)": SKY},
    "Score Basis": {"Validated breaches": PLUM, "Raw alerts (untriaged)": LAVENDER},
    "Risk Band": {"High risk (< 70)": VIOLET, "Watch (70-85)": LAVENDER, "OK (>= 85)": PALE_BLUE},
    "Employment": {"Employed": PLUM, "Agency": SKY},
    "Due Status": {"Overdue": VIOLET, "Due in 0-14 days": LAVENDER, "Due in 15-30 days": PALE_BLUE, "OK (> 30 days)": SKY},
    "Vehicle Group": {"Car": LAVENDER, "LCV": SKY, "HGV": PLUM},
    "Firmware": {"38.6": VIOLET, "42.4": PLUM},
    "Fuel Type": {"Diesel": PLUM, "BEV": SKY, "PHEV": VIOLET, "HEV (self-charging)": PALE_BLUE, "Petrol": LAVENDER},
    "Charge Location": {"Home": PALE_BLUE, "Depot": SKY, "Public": VIOLET},
    "Device Firmware": {"fw 38.6": VIOLET, "fw 42.4": PLUM},
    "Threshold Label": {"0.8x live": LAVENDER, "1.0x live": PLUM, "1.2x live": SKY},
}
SKY_SEQUENTIAL = {"Safety Score", "Alerts at Location"}
