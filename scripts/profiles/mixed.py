"""Profile "mixed" - Project 6 Option C: Aldermoor Field Services, a UK utility & infrastructure field-services contractor.

Mixed fleet of ~1,860 vehicles: company cars (BEV / PHEV / petrol, private use permitted and taxed as BIK), hybrid
pool cars that replaced the grey fleet (business use only), engineer vans, electric vans, 3.5t crew / welfare vans,
4x4 pickups and HGVs (7.5t tippers, 18t jetters / tankers, 26t crane / grab lorries) working from 12 depots across the
Midlands and the Welsh borders, with 24/7 emergency response from three hubs.

The story: the v1 rule set was "one size fits all" - posted speed limits for every vehicle, ignition time as a proxy
for HGV driving time, any movement outside 07:00-18:00 flagged as misuse. Rule set PAR-25 ("policy-aware rules")
joins three extra feeds - the fleet policy register (company car vs pool vs commercial), the HR on-call rota and the
tachograph driver-card activity - and adds vehicle-class thresholds. It was piloted at Warwick and Nottingham from
2 Jun 2025 and went live fleet-wide on 1 Sep 2025.  SYNTHETIC DATA - Aldermoor Field Services is fictional.
"""
import numpy as np
import pandas as pd

# ratio t1 = v1 threshold / v2 threshold (v1 fires on candidates with metric / v2 threshold >= t1)
RULES = [
    # id,   name,                                   category,          sev,      unit,                                   v1,    v2,    t1,    safety weight
    ("SPD", "Speeding (vehicle-class limits)",      "Driver safety",   "Medium", "mph over limit",                       5.0,   6.0,   0.833, 1.0),
    ("HBR", "Harsh braking",                        "Driver safety",   "Medium", "g (decel)",                            0.32,  0.42,  0.762, 0.8),
    ("HAC", "Harsh acceleration",                   "Driver safety",   "Medium", "g (accel)",                            0.28,  0.33,  0.85,  0.5),
    ("SBT", "Seatbelt unbuckled in motion",         "Driver safety",   "High",   "seconds",                              5.0,   30.0,  0.167, 1.2),
    ("COL", "Possible collision",                   "Incident",        "High",   "g (impact)",                           1.8,   2.5,   0.72,  3.0),
    ("DHR", "Drivers' hours: 4h30 without a break", "Legal compliance", "High",  "minutes driving without a 45-min break", 270.0, 270.0, 1.0,  1.0),
    ("PRV", "Out-of-policy private use",            "Policy compliance", "Medium", "miles outside working time",          0.5,   10.0,  0.05,  0.0),
    ("IDL", "Excessive idling",                     "Efficiency",      "Low",    "minutes",                              3.0,   5.0,   0.60,  0.0),
    ("EVC", "EV departed with insufficient charge", "EV & energy",     "Medium", "planned miles as % of remaining range", 72.0,  90.0,  0.80,  0.0),
    ("ENG", "Engine / vehicle fault (MIL on)",      "Vehicle health",  "Medium", "occurrences in 24h",                   1.0,   2.0,   0.50,  0.0),
]
RULE_LOGIC = {
    "SPD": ("Speed >= posted limit + 5 mph for 10 s, every vehicle on the posted limit",
            "Speed >= applicable limit + 10% + 2 mph for 20 s; applicable limit = posted limit capped by the vehicle-class limit "
            "(vans > 2t and HGVs: 50 mph single / 60 mph dual carriageway); 11 stale speed-map segments corrected"),
    "HBR": ("Deceleration >= 0.32 g, all vehicles", "Cars >= 0.42 g, vans >= 0.38 g, HGVs >= 0.30 g; EV one-pedal regenerative braking filtered"),
    "HAC": ("Acceleration >= 0.28 g, all powertrains", "Petrol / diesel >= 0.33 g; battery-electric cars and vans >= 0.42 g (instant torque)"),
    "SBT": ("Unbuckled for 5 s at any speed", "Unbuckled for 30 s above 15 mph (streetworks site shuttles exempt)"),
    "COL": ("Impact >= 1.8 g", "Impact >= 2.5 g with speed drop >= 10 mph within 2 s (pothole / tipper-body / grab filter)"),
    "DHR": ("Ignition-on time >= 4h30 without a 45-min ignition-off break (HGV)",
            "Tachograph driver-card DRIVING mode >= 4h30 without a qualifying break (EU 561/2006 / AETR); PTO and other-work time excluded"),
    "PRV": ("Any movement outside 07:00-18:00 Mon-Fri, every vehicle",
            "Pool cars and commercial vehicles only, >= 10 miles outside working time; company cars (private use taxed as BIK) "
            "and engineers on the HR on-call rota excluded"),
    "IDL": ("Idling >= 3 min", "Idling >= 5 min; exempt when PTO active (jetter / crane / grab) or first 10 min below 3 C"),
    "EVC": ("State of charge assumes a 60-mile day: fires when 60 mi >= 72% of remaining range (OBD state of charge)",
            "Planned route from the work-management system >= 90% of remaining range (OEM API state of charge)"),
    "ENG": ("Any MIL-on fault", "MIL-on fault seen >= 2 times in 24 h, or any high / critical severity fault"),
}

PROFILE = {
    "company": "Aldermoor Field Services",
    "short": "Aldermoor",
    "project_slug": "fleet-telematics-mixed",
    "file_stem": "AldermoorMixedFleet",
    "start": "2024-04-01",                 # two financial years: FY2024/25 and FY2025/26
    "end": "2026-03-31",
    "rule_change_date": "2025-09-01",      # PAR-25 fleet-wide go-live
    "pilot_date": "2025-06-02",            # PAR-25 pilot at Warwick (HQ) and Nottingham
    "firmware_campaign": ("2025-10-06", "2025-11-28"),
    "n_vehicles": 1860,
    "drivers_per_vehicle": 1.08,
    # depot_id, name, region, nation, lat, lon, share of fleet, operating pattern, pilot, climate offset C, signal factor
    "depots": [
        ("WAR", "Warwick (HQ)",                "West Midlands", "England", 52.2820, -1.5850, 0.09, "Day",  True,  0.0, 1.0),
        ("BHM", "Birmingham (Tyseley)",        "West Midlands", "England", 52.4660, -1.8330, 0.13, "24/7", False, 0.4, 1.0),
        ("WOL", "Wolverhampton (Bilston)",     "West Midlands", "England", 52.5660, -2.0750, 0.08, "Day",  False, 0.2, 1.0),
        ("STK", "Stoke-on-Trent (Etruria)",    "West Midlands", "England", 53.0180, -2.1960, 0.08, "24/7", False, -0.6, 1.0),
        ("NOT", "Nottingham (Colwick)",        "East Midlands", "England", 52.9600, -1.0960, 0.11, "24/7", True,  -0.3, 1.0),
        ("DER", "Derby (Pride Park)",          "East Midlands", "England", 52.9150, -1.4480, 0.07, "Day",  False, -0.5, 1.0),
        ("LEI", "Leicester (Beaumont Leys)",   "East Midlands", "England", 52.6600, -1.1500, 0.09, "Day",  False, -0.2, 1.0),
        ("WOR", "Worcester (Blackpole)",       "West Midlands", "England", 52.2150, -2.2010, 0.07, "Day",  False, 0.3, 1.1),
        ("HER", "Hereford (Rotherwas)",        "West Midlands", "England", 52.0330, -2.6990, 0.06, "Day",  False, 0.2, 1.8),
        ("SHR", "Shrewsbury (Battlefield)",    "West Midlands", "England", 52.7350, -2.7330, 0.07, "Day",  False, -0.4, 1.5),
        ("WRX", "Wrexham (Industrial Estate)", "Wales",         "Wales",   53.0560, -2.9440, 0.07, "Day",  False, -0.6, 1.6),
        ("TEL", "Telford (Hortonwood)",        "West Midlands", "England", 52.7150, -2.4600, 0.08, "Day",  False, -0.3, 1.1),
    ],
    # class, group, share, powertrain, (make/model choices), mpg (UK) or mi/kWh for electric, miles/day, avg mph, idle L/h, stops/day
    "classes": [
        ("Company car (BEV)",   "Car", 0.10, "Electric",      ["Tesla Model 3", "Kia EV6", "Skoda Enyaq"], 3.5, 54, 34, 0.0, 4),
        ("Company car (PHEV)",  "Car", 0.05, "Petrol PHEV",   ["BMW 330e", "Volvo XC60 Recharge", "Kia Sportage PHEV"], 47.0, 58, 34, 0.5, 4),
        ("Company car (ICE)",   "Car", 0.03, "Petrol",        ["VW Golf 1.5 TSI", "Ford Kuga 1.5 EcoBoost", "Skoda Octavia 1.5 TSI"], 43.0, 56, 34, 0.6, 4),
        ("Pool car (HEV)",      "Car", 0.06, "Petrol hybrid", ["Toyota Corolla Hybrid", "Toyota C-HR Hybrid", "Kia Niro HEV"], 57.0, 66, 36, 0.3, 3),
        ("Small van",           "LCV", 0.20, "Diesel",        ["Ford Transit Connect", "Vauxhall Combo Cargo", "Citroen Berlingo"], 46.0, 58, 22, 0.6, 6),
        ("Electric van",        "LCV", 0.12, "Electric",      ["Ford E-Transit Custom", "Vauxhall Vivaro Electric", "Renault Kangoo E-Tech"], 2.7, 52, 22, 0.0, 6),
        ("Crew van (3.5t)",     "LCV", 0.20, "Diesel",        ["Ford Transit 350 Double Cab", "Mercedes-Benz Sprinter 315 Crew", "Iveco Daily 35S Crew"], 29.0, 68, 24, 0.9, 4),
        ("4x4 pickup",          "LCV", 0.06, "Diesel",        ["Toyota Hilux", "Ford Ranger", "Isuzu D-Max"], 30.0, 76, 27, 0.8, 4),
        ("7.5t tipper",         "HGV", 0.10, "Diesel",        ["Isuzu Forward N75 tipper", "DAF LF 180 tipper", "Iveco Eurocargo 75E tipper"], 16.0, 84, 25, 1.2, 8),
        ("18t jetter / tanker", "HGV", 0.05, "Diesel",        ["DAF CF 18t jetvac", "Scania P280 jetter", "Volvo FE 18t tanker"], 9.5, 92, 27, 2.4, 5),
        ("26t crane / grab",    "HGV", 0.03, "Diesel",        ["Scania P320 grab", "DAF CF 26t crane", "Volvo FM 26t grab"], 8.0, 102, 29, 2.0, 6),
    ],
    # known false-positive hotspots. kind: stale speed-map segment / junction / rural lane
    "hotspots": [
        ("WAR", "A46 Warwick bypass (expired 50 roadworks limit)", "Stale speed-map segment", 52.2950, -1.6070),
        ("WAR", "A429 / A46 Longbridge roundabout", "Junction", 52.2700, -1.6030),
        ("BHM", "A45 Coventry Road, Small Heath (map 30, actual 40)", "Stale speed-map segment", 52.4700, -1.8550),
        ("BHM", "A4040 / A45 Swan island", "Junction", 52.4560, -1.8230),
        ("WOL", "A463 Black Country Route (map 40, actual 50)", "Stale speed-map segment", 52.5730, -2.0560),
        ("STK", "A500 Queensway (expired 40 roadworks limit)", "Stale speed-map segment", 53.0120, -2.2010),
        ("STK", "A50 / A500 Stoke junction", "Junction", 52.9980, -2.1810),
        ("NOT", "A52 Clifton Bridge (map 40, actual 50)", "Stale speed-map segment", 52.9310, -1.1690),
        ("NOT", "A6514 Ring Road / Colwick Loop Road", "Junction", 52.9640, -1.1100),
        ("DER", "A38 Little Eaton (expired 40 roadworks limit)", "Stale speed-map segment", 52.9590, -1.4600),
        ("LEI", "A563 Outer Ring Road / A50 Groby Road", "Junction", 52.6560, -1.1700),
        ("WOR", "A4440 Southern Link Road (expired 40 roadworks limit)", "Stale speed-map segment", 52.1700, -2.2080),
        ("HER", "Rotherwas access lanes (single track)", "Rural lane", 52.0280, -2.6860),
        ("HER", "B4399 / Holme Lacy lanes", "Rural lane", 52.0200, -2.6600),
        ("SHR", "A5 / A49 Preston Boats junction", "Junction", 52.7000, -2.7200),
        ("SHR", "B4386 Shropshire lanes", "Rural lane", 52.6900, -2.8600),
        ("WRX", "A483 J5 Wrexham (map 30, actual 50)", "Stale speed-map segment", 53.0390, -3.0090),
        ("WRX", "A525 Ruthin Road lanes", "Rural lane", 53.0480, -3.0400),
        ("TEL", "M54 J4 slip (map 30, actual 60)", "Stale speed-map segment", 52.6800, -2.4300),
    ],
    # analyst team: reviews the whole team can complete per working day (Mon-Fri 08:00-17:30)
    "analyst_capacity_per_day": 1200,
    "sla_hours": {"High": 4, "Medium": 24, "Low": 72},
    "pbi_footer": ("SYNTHETIC DATA - Aldermoor Field Services is a fictional UK utility & infrastructure field-services contractor. Records are "
                   "generated in the shape of Geotab (MyGeotab) exports plus a fleet asset register; CO2e uses DESNZ 2024 factors; BIK rates are "
                   "HMRC 2025/26 (illustrative). Drivers are pseudonymised (DRV- keys)."),
    "tableau_footer": ("SYNTHETIC DATA - Aldermoor Field Services is a fictional UK field-services contractor. Records are generated in the shape of "
                       "Geotab (MyGeotab) exports + a fleet asset register; CO2e uses DESNZ 2024 factors; BIK uses HMRC 2025/26 rates (illustrative). "
                       "Drivers are pseudonymised (DRV- keys)."),
    "vehicle_prefix": "AFS",
    "hr_salt": "aldermoor-hr-2024",
    "agency_share": 0.08,
    "shift_probs": {"24/7": [.20, .55, .10, .15], "Day": [.30, .65, .05, 0]},
    "swap_rate": {"Company car (BEV)": 0.01, "Company car (PHEV)": 0.01, "Company car (ICE)": 0.01, "Pool car (HEV)": 0.85,
                  "Small van": 0.08, "Electric van": 0.08, "Crew van (3.5t)": 0.20, "4x4 pickup": 0.12},
    "cold_snaps": [("2024-11-19", 6, -4.0), ("2025-01-06", 10, -5.5), ("2025-02-17", 6, -3.0), ("2025-11-24", 7, -4.0), ("2026-01-05", 12, -6.0)],
    "wet_depots": ["HER", "WRX", "SHR"],
    "urban_depots": ["BHM", "WOL", "LEI"],
    "poor_maint_depots": ["HER", "WRX"],
    "harness": ("LCV", 0, 0),
    "idle_share": {"HGV": 0.15, "Car": 0.05},
    "unassigned_rate": {"HGV": 0.004, "Car": 0.003, "LCV": 0.018},
    "mwy_groups": ["HGV", "Car"],
    "dup_p": (0.12, 0.03),
    "groups": ["Car", "LCV", "HGV"],
    "firmware": ("38.6", "42.4"),
    "pilot_scope": "Pilot (WAR, NOT)",
    "pilot_label": "Pilot depots (WAR, NOT)",
    "change_tickets": ("CHG-3107", "CHG-3152"),
    "ruleset": "PAR-25",
    "gate_label": "depot yard & gate",
    "gate_reason": "Yard manoeuvres",
    "area_label": "work area",
    "area_type": "Work area",
    "hotspot_reasons": {"Stale speed-map segment": "Expired roadworks limit in speed map", "Junction": "Junction stop-start",
                        "Rural lane": "Rural lane / pothole"},
    "corridors": [("M6 J4-J10a corridor", 52.55, -1.95, "BHM"), ("M42 J3a-J9 corridor", 52.45, -1.72, "BHM"), ("M40 J13-J15 corridor", 52.27, -1.58, "WAR"),
                  ("M6 J13-J16 corridor", 52.92, -2.20, "STK"), ("M1 J24-J26 corridor", 52.90, -1.25, "NOT"), ("A50 / A38 corridor", 52.92, -1.47, "DER"),
                  ("M1 J21-J22 / A46 corridor", 52.62, -1.20, "LEI"), ("M5 J5-J7 corridor", 52.22, -2.15, "WOR"), ("A49 Hereford - Leominster corridor", 52.12, -2.72, "HER"),
                  ("A5 / M54 corridor", 52.70, -2.65, "SHR"), ("A483 corridor", 53.00, -3.00, "WRX"), ("M54 J3-J6 corridor", 52.68, -2.40, "TEL"),
                  ("M6 Toll corridor", 52.62, -1.90, "WOL")],
    "model_title": "Aldermoor Mixed Fleet Telematics",
    "theme_src": "aldermoor_fortune500_theme.json",
    "theme_file": "AldermoorFortune500.json",
    "co2_note": "DESNZ 2024 factors: diesel 2.513 kg/L, petrol 2.084 kg/L, grid 0.207 kg/kWh",
    "fig1_headroom": 1.22,
    "extra_tables": [],
    "extra_rels": [],
    "grain": {
        "dim_date": "One row per calendar day (1 Apr 2024 - 31 Mar 2026, FY2024/25-FY2025/26), with working-day flag and PAR-25 rule period",
        "dim_vehicle": "One row per vehicle / Geotab device (1,860), joined to the fleet asset register (policy, P11D, CO2, BIK band, home charger)",
        "dim_location": "One row per mapped place: depot yards, noise hotspots, work-area cells, motorway corridors (+ L-PRIVATE)",
        "fact_trip_daily": "One row per in-service vehicle per day (zeros on inactive days), incl. private miles, on-call flag and charging kWh / cost",
        "fact_maintenance": "One row per vehicle x inspection type (snapshot 31 Mar 2026)",
    },
}

# per-rule "<label> per 1k mi" DAX measures and the Tableau safety-event columns
RATE_MEASURES = [("SPD", "Speeding"), ("HBR", "Harsh Braking"), ("HAC", "Harsh Acceleration"), ("SBT", "Seatbelt"),
                 ("DHR", "Drivers Hours"), ("PRV", "Private Use")]
SAFETY_EVENTS = [("SPD", "Speeding Events", "Speeding"), ("HBR", "Harsh Braking Events", "Harsh braking"),
                 ("HAC", "Harsh Acceleration Events", "Harsh acceleration"), ("SBT", "Seatbelt Events", "Seatbelt"),
                 ("COL", "Collision Events", "Possible collision"), ("DHR", "Drivers Hours Events", "Drivers' hours (HGV)")]
MINUTE_RULES = ["IDL", "DHR"]              # metric is minutes -> event duration
SECOND_RULES = ["SBT"]
EXTRA_TRIP_COLUMNS = ["private_mi", "business_mi", "on_call_day", "charge_home_kwh", "charge_depot_kwh", "charge_public_kwh", "charge_cost_gbp"]
EXTRA_TRIP_CAPTIONS = {"private_mi": "Private Miles", "business_mi": "Business Miles", "on_call_day": "On Call Days",
                       "charge_home_kwh": "Charge Home Kwh", "charge_depot_kwh": "Charge Depot Kwh", "charge_public_kwh": "Charge Public Kwh",
                       "charge_cost_gbp": "Charge Cost Gbp"}
TARIFF_GBP_PER_KWH = {"home": 0.085, "depot": 0.245, "public": 0.69}    # off-peak home (reimbursed), depot contract, public rapid ex-VAT

OUTCOMES = {
    "default": (["Coaching conversation", "Formal warning", "No further action - explained", "Training booked"], [.55, .10, .25, .10]),
    "COL": (["Incident report & insurer notified", "Vehicle defect raised", "No further action - explained"], [.55, .25, .20]),
    "ENG": (["Vehicle defect raised - workshop booked", "VOR - vehicle off road"], [.8, .2]),
    "DHR": (["Tachograph infringement letter + retraining", "Job scheduling reviewed with planner", "Formal warning"], [.50, .35, .15]),
    "PRV": (["Private mileage recharged (HMRC)", "Unauthorised use - disciplinary", "Coaching conversation", "No further action - explained"],
            [.40, .20, .25, .15]),
    "EVC": (["Home charger fault logged", "Plug-in policy reminder", "Charge-card / public charging reviewed"], [.35, .45, .20]),
}

# code, description, system, severity, applies, base rate per active vehicle-day, modifier
DTC = [
    ("P2002", "Diesel particulate filter efficiency below threshold", "Aftertreatment", "Medium", "dvan", 0.0012, "urban"),
    ("P2463", "Diesel particulate filter soot accumulation", "Aftertreatment", "High", "dvan", 0.0008, "urban"),
    ("P20EE", "SCR NOx catalyst efficiency below threshold", "Aftertreatment", "Medium", "dvan", 0.0006, "winter"),
    ("P0420", "Catalyst system efficiency below threshold", "Aftertreatment", "Low", "petrol", 0.0005, ""),
    ("P0562", "System voltage low", "Electrical", "Low", "all", 0.0008, "winter"),
    ("B1325", "12 V auxiliary battery low (EV)", "Electrical", "Medium", "ev", 0.0014, "winter"),
    ("P0AA6", "High-voltage battery isolation fault", "HV battery", "Critical", "ev", 0.0004, ""),
    ("P1E00", "On-board charger fault", "Charging", "Medium", "ev", 0.0008, "winter"),
    ("P0A80", "Replace hybrid battery pack", "HV battery", "High", "hybrid", 0.0002, ""),
    ("P0A93", "Hybrid inverter cooling system performance", "Cooling", "Medium", "hybrid", 0.0005, "summer"),
    ("C1A00", "Tyre pressure low (TPMS)", "Tyres", "Low", "car", 0.0011, "winter"),
    ("U0100", "Lost communication with engine control module", "Network", "Medium", "all", 0.0003, ""),
    ("C0035", "Left front wheel speed sensor circuit", "Brakes / ABS", "High", "all", 0.0003, ""),
    ("SPN 3251 FMI 0", "DPF differential pressure high", "Aftertreatment", "High", "hgv", 0.0012, ""),
    ("SPN 4364 FMI 18", "SCR conversion efficiency low", "Aftertreatment", "Medium", "hgv", 0.0010, "winter"),
    ("SPN 1761 FMI 1", "AdBlue (DEF) tank level very low", "Aftertreatment", "Medium", "hgv", 0.0014, ""),
    ("SPN 100 FMI 1", "Engine oil pressure very low", "Engine", "Critical", "diesel", 0.00008, ""),
    ("SPN 110 FMI 0", "Engine coolant temperature high", "Cooling", "Critical", "hgv", 0.00012, "summer"),
    ("SPN 1067 FMI 2", "ABS modulator valve fault", "Brakes / ABS", "High", "hgv", 0.0003, ""),
    ("SPN 2659 FMI 4", "PTO hydraulic pressure low (jetter / crane)", "PTO / body", "High", "pto", 0.0022, ""),
    ("SPN 1638 FMI 0", "Hydraulic oil temperature high (PTO)", "PTO / body", "Medium", "pto", 0.0016, "summer"),
    ("SPN 168 FMI 1", "Battery potential (voltage) low", "Electrical", "Low", "hgv", 0.0008, "winter"),
]

# HMRC company car BIK appropriate percentages 2025/26 (illustrative; check HMRC for the year in question)
def bik_rate(co2, e_range):
    if co2 == 0:
        return 0.03
    if co2 <= 50:
        return 0.03 if e_range >= 130 else 0.06 if e_range >= 70 else 0.09 if e_range >= 40 else 0.13 if e_range >= 30 else 0.15
    if co2 <= 54:
        return 0.16
    return min(0.17 + ((co2 - 55) // 5) * 0.01, 0.37)


CLASS1A_NIC = 0.15                          # employer Class 1A NIC on benefits in kind from 6 Apr 2025
P11D = {"Tesla Model 3": 39990, "Kia EV6": 45595, "Skoda Enyaq": 41810, "BMW 330e": 46850, "Volvo XC60 Recharge": 58055,
        "Kia Sportage PHEV": 40645, "VW Golf 1.5 TSI": 28995, "Ford Kuga 1.5 EcoBoost": 32930, "Skoda Octavia 1.5 TSI": 27860,
        "Toyota Corolla Hybrid": 30315, "Toyota C-HR Hybrid": 32745, "Kia Niro HEV": 30245}
LIST_PRICE = {"Small van": 24500, "Electric van": 42000, "Crew van (3.5t)": 41500, "4x4 pickup": 38500, "7.5t tipper": 76000,
              "18t jetter / tanker": 186000, "26t crane / grab": 168000}
CO2 = {"Petrol PHEV": {"BMW 330e": (30, 37), "Volvo XC60 Recharge": (22, 49), "Kia Sportage PHEV": (25, 43)},
       "Petrol": {"VW Golf 1.5 TSI": (128, 0), "Ford Kuga 1.5 EcoBoost": (152, 0), "Skoda Octavia 1.5 TSI": (126, 0)},
       "Petrol hybrid": {"Toyota Corolla Hybrid": (104, 0), "Toyota C-HR Hybrid": (108, 0), "Kia Niro HEV": (102, 0)}}
VAN_CO2 = {"Small van": 142, "Crew van (3.5t)": 228, "4x4 pickup": 236}
FUEL_TYPE = {"Electric": "BEV", "Petrol PHEV": "PHEV", "Petrol": "Petrol", "Petrol hybrid": "HEV (self-charging)", "Diesel": "Diesel"}
POLICY_CC = "Company car - private use permitted (BIK)"
POLICY_POOL = "Pool car - business use only"
POLICY_COM = "Commercial - business use only"
POLICY_ONCALL = "Commercial - on-call home start permitted"
STATE = {}


# =========================================================================== generator hooks (E = the engine module)
def peak_days(dates):
    """Freeze-thaw season: burst mains and emergency call-outs peak December-February."""
    return np.isin(dates.month, [12, 1, 2])


def _company_car(cls):
    return np.char.startswith(np.asarray(cls).astype(str), "Company car")


def relocate_vehicles(E):
    """The three 24/7 emergency hubs carry most of the jetters / tankers and crane lorries."""
    big = np.isin(E.cls.vehicle_class.values[E.v_cls], ["18t jetter / tanker", "26t crane / grab"])
    hub_ids = np.where(E.dep.pattern.values == "24/7")[0]
    move = big & (E.rng.random(E.NV) < 0.6)
    E.v_dep[move] = E.rng.choice(hub_ids, move.sum())


def vehicle_attributes(E):
    rng, veh, NV = E.rng, E.veh, E.NV
    car = (veh.class_group == "Car").values
    yr_car = rng.choice([2022, 2023, 2024, 2025], NV, p=[.14, .30, .36, .20])          # 3-4 year car leases
    yr_com = rng.choice([2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025], NV, p=[.05, .08, .12, .16, .19, .19, .14, .07])
    veh["model_year"] = np.where(car, yr_car, yr_com)
    ev = (veh.powertrain == "Electric").values
    veh.loc[ev, "model_year"] = rng.choice([2022, 2023, 2024, 2025], ev.sum(), p=[.12, .28, .36, .24])
    veh["has_tail_lift"] = (veh.vehicle_class == "Crew van (3.5t)").values & (rng.random(NV) < 0.10)
    veh["refrigerated"] = False
    # ---- fleet asset register (policy, P11D, CO2, BIK, home charger)
    cls = veh.vehicle_class.values
    cc = _company_car(cls)
    pool = cls == "Pool car (HEV)"
    com = ~car
    p247 = E.dep.pattern.values[E.v_dep] == "24/7"
    oncall = com & (veh.class_group.values == "LCV") & (rng.random(NV) < np.where(p247, 0.40, 0.12))
    veh["usage_policy"] = np.select([cc, pool, oncall], [POLICY_CC, POLICY_POOL, POLICY_ONCALL], POLICY_COM)
    veh["on_call_eligible"] = oncall
    veh["fuel_type"] = veh.powertrain.map(FUEL_TYPE).values
    co2, erange, p11d, rate = [], [], [], []
    for c_, pt, mm in zip(cls, veh.powertrain.values, veh.make_model.values):
        if pt == "Electric":
            g, r_ = 0, 0
        elif pt in CO2:
            g, r_ = CO2[pt][mm]
            g += int(rng.integers(-2, 3))
        else:
            g, r_ = VAN_CO2.get(c_, np.nan), 0
        co2.append(g)
        erange.append(r_ if pt == "Petrol PHEV" else (int(rng.integers(255, 330)) if (pt == "Electric" and c_.startswith("Company")) else 0))
        p11d.append(P11D.get(mm, np.nan) if c_.startswith("Company") else np.nan)
        rate.append(bik_rate(g, erange[-1]) if c_.startswith("Company") else np.nan)
    veh["co2_gkm"] = co2
    veh["electric_range_mi"] = erange
    veh["p11d_gbp"] = p11d
    veh["list_price_gbp"] = [P11D.get(mm) if c_ in ("Company car (BEV)", "Company car (PHEV)", "Company car (ICE)", "Pool car (HEV)")
                             else LIST_PRICE.get(c_) for c_, mm in zip(cls, veh.make_model.values)]
    veh["bik_rate"] = rate
    veh["home_charger"] = np.where(cls == "Company car (BEV)", rng.random(NV) < 0.92,
                                   np.where(cls == "Company car (PHEV)", rng.random(NV) < 0.85,
                                            np.where(cls == "Electric van", rng.random(NV) < 0.45, False)))
    veh["tacho_fitted"] = veh.class_group.values == "HGV"
    lease_days = rng.integers(60, 1000, NV)
    veh["lease_end"] = np.where(car, (pd.Timestamp(E.P["end"]) + pd.to_timedelta(lease_days, unit="D")).strftime("%Y-%m-%d"), None)


def activity_prob(E):
    """Company cars work weekdays and are used privately at weekends; pool cars only on working days;
    vans and HGVs at the 24/7 hubs cover weekend emergencies; freeze-thaw season lifts emergency work."""
    dow, peak, bh = E.dow, E.is_peak, E.is_bh
    cls = E.veh.vehicle_class.values
    grp = E.veh.class_group.values
    p247 = E.dep.pattern.values[E.v_dep] == "24/7"
    cc, pool, lcv, hgv = _company_car(cls), cls == "Pool car (HEV)", grp == "LCV", grp == "HGV"
    p_wd = np.select([cc, pool, lcv], [0.80, 0.62, 0.88], 0.85)
    p_sat = np.select([cc, pool, lcv & p247, lcv, hgv & p247], [0.48, 0.04, 0.30, 0.10, 0.35], 0.14)
    p_sun = np.select([cc, pool, lcv & p247, lcv, hgv & p247], [0.42, 0.02, 0.22, 0.05, 0.20], 0.06)
    prob = np.where(dow[None, :] < 5, p_wd[:, None], np.where(dow[None, :] == 5, p_sat[:, None], p_sun[:, None]))
    ops = (lcv | hgv)[:, None]
    prob = np.where(peak[None, :] & ops, np.minimum(prob + np.where(dow[None, :] < 5, 0.04, 0.10), 0.97), prob)
    bh_p = np.select([cc, pool, lcv & p247, hgv & p247], [0.40, 0.02, 0.20, 0.15], 0.04)
    return np.where(bh[None, :], bh_p[:, None], prob)


def after_hours(E):
    rng, NA, vi, ti = E.rng, E.NA, E.vi, E.ti
    cls = E.cl.vehicle_class.values
    cc = _company_car(cls)
    weekend = E.dow[ti] >= 5
    on_call = E.veh.on_call_eligible.values[vi] & (rng.random(NA) < np.where(weekend, 0.6, 0.18))
    callout = on_call & (rng.random(NA) < np.where(E.is_peak[ti], 0.55, 0.35))
    STATE["on_call"], STATE["callout"] = on_call, callout
    ah = np.where(callout, rng.gamma(2.0, 55, NA), 0) + np.where(cc, rng.gamma(1.6, 25, NA) * (rng.random(NA) < 0.6), 0)
    private_trips = np.where(cc, rng.poisson(np.where(weekend, 3.0, 1.2)), 0)
    return ah, private_trips


def extra_trip_columns(E):
    """Private vs business miles, on-call flag and EV / PHEV charging (kWh by location, cost)."""
    rng, NA, vi, ti = E.rng, E.NA, E.vi, E.ti
    cls = E.cl.vehicle_class.values
    grp = E.cl.class_group.values
    pt = E.cl.powertrain.values
    miles = E.miles
    cc, pool, lcv = _company_car(cls), cls == "Pool car (HEV)", grp == "LCV"
    weekend = (E.dow[ti] >= 5) | E.is_bh[ti]
    risk = E.drv.risk.values[E.drv_i]
    priv_share = rng.beta(2.0, 7.0, NA)
    private_mi = np.where(cc, np.where(weekend, miles, miles * priv_share), 0.0)
    prv = (pool | lcv) & ~STATE["on_call"] & (rng.random(NA) < 0.0006 * risk * np.where(pool, 1.4, 1.0))
    private_mi = np.where(prv, rng.gamma(2.0, 9.0, NA) + 6.0, private_mi)
    STATE["prv_day"] = prv
    bev, phev = pt == "Electric", pt == "Petrol PHEV"
    home = E.veh.home_charger.values[vi].astype(bool)
    need = np.where(bev, E.kwh * 1.10, np.where(phev, miles * 0.35 / 3.0 * 1.10, 0.0))     # 10% charging losses
    missed = bev & (rng.random(NA) < 0.009 * risk * np.where(home, 1.0, 0.5))
    STATE["missed_charge"] = missed
    car = grp == "Car"
    winter = np.isin(E.dates.month.values[ti], [11, 12, 1, 2, 3])
    h = np.where(home, np.where(car, 0.78, 0.55), 0.0)
    d = np.where(car, np.where(home, 0.06, 0.45), np.where(home, 0.30, 0.78))
    pub = np.clip(1 - h - d, 0.04, None) + np.where(winter, 0.07, 0.0)
    h = np.where(missed, 0.05, h) * rng.lognormal(0, 0.15, NA)
    d = np.where(missed, 0.10, d) * rng.lognormal(0, 0.15, NA)
    pub = np.where(missed, 0.85, pub) * rng.lognormal(0, 0.25, NA)
    tot = h + d + pub
    hk, dk, pk = need * h / tot, need * d / tot, need * pub / tot
    T = TARIFF_GBP_PER_KWH
    return {"private_mi": private_mi.round(2), "business_mi": np.clip(miles - private_mi, 0, None).round(2),
            "on_call_day": STATE["on_call"].astype(int), "charge_home_kwh": hk.round(2), "charge_depot_kwh": dk.round(2),
            "charge_public_kwh": pk.round(2), "charge_cost_gbp": (hk * T["home"] + dk * T["depot"] + pk * T["public"]).round(2)}


def _masks(E):
    cls, grp, pt = E.A_cls, E.A_grp, E.cl.powertrain.values
    return dict(cls=cls, car=grp == "Car", lcv=grp == "LCV", hgv=grp == "HGV", cc=_company_car(cls), pool=cls == "Pool car (HEV)",
                bev=pt == "Electric", phev=pt == "Petrol PHEV",
                # vans over 2t (non car-derived) and HGVs have lower national limits: 50 mph single / 60 mph dual carriageway
                vanlim=np.isin(cls, ["Crew van (3.5t)", "Electric van", "7.5t tipper", "18t jetter / tanker", "26t crane / grab"]),
                pto=np.isin(cls, ["18t jetter / tanker", "26t crane / grab"]), tipper=np.isin(cls, ["7.5t tipper", "26t crane / grab"]))


def emit_candidates(E):
    rng, NA, emit, area, at_gate, at_hot, has_hot, gamma = E.rng, E.NA, E.emit, E.area, E.at_gate, E.at_hot, E.has_hot, E.gamma
    A_risk, A_rain, A_agency, tm, vi, ti = E.A_risk, E.A_rain, E.A_agency, E.tm, E.vi, E.ti
    k = _masks(E)
    car, lcv, hgv, cc, bev = k["car"], k["lcv"], k["hgv"], k["cc"], k["bev"]
    weekend = (E.dow[ti] >= 5) | E.is_bh[ti]
    rural = np.isin(E.dep_ids[E.A_dep], ["HER", "SHR", "WRX"])
    genuine_r = lambda n: 0.9 + gamma(2.0, 0.36, n)          # noqa: E731
    # --- speeding: posted-limit breaches (seen by v1 and v2) + vehicle-class limit breaches (v1 blind: posted limit only)
    emit("SPD", 0.030 * A_risk * np.select([car, hgv], [1.25, 0.5], 1.0), lambda n: 0.9 + gamma(2.0, 0.5, n), True, "Genuine breach", lambda i: area(i, 0.5))
    emit("SPD", 0.020 * A_risk * k["vanlim"] * np.where(hgv, 1.3, 1.0), lambda n: 1.0 + gamma(2.0, 0.45, n), True, "Genuine breach",
         lambda i: area(i, 0.2), v1_blind=True)
    mm = has_hot("Stale speed-map segment")
    emit("SPD", 0.045 * mm * np.where(hgv, 0.7, 1.0), lambda n: 2.0 + gamma(2.0, 1.1, n), False, "Expired roadworks limit in speed map",
         at_hot("Stale speed-map segment"), 0.93)
    emit("SPD", 0.040 * np.ones(NA), lambda n: 0.5 + gamma(1.5, 0.21, n), False, "GPS drift / brief overshoot", lambda i: area(i, 0.4))
    # --- harsh braking (HGV v2 threshold is LOWER than v1: 0.30 g vs 0.32 g)
    emit("HBR", 0.028 * A_risk * np.where(hgv, 0.9, 1.0) * np.where(A_rain > 5, 1.2, 1.0), genuine_r, True, "Genuine breach", lambda i: area(i, 0.4))
    emit("HBR", 0.12 * bev, lambda n: 0.78 + gamma(2.0, 0.11, n), False, "EV one-pedal regenerative braking", lambda i: area(i, 0.3), 0.90)
    emit("HBR", 0.032 * has_hot("Junction"), lambda n: 0.62 + gamma(2.0, 0.12, n), False, "Junction stop-start", at_hot("Junction"))
    emit("HBR", 0.045 * has_hot("Rural lane"), lambda n: 0.70 + gamma(2.0, 0.10, n), False, "Rural lane / pothole", at_hot("Rural lane"))
    # --- harsh acceleration (battery-electric company cars dominate the v1 noise)
    emit("HAC", 0.015 * A_risk * np.where(car, 1.3, 1.0), genuine_r, True, "Genuine breach", lambda i: area(i, 0.3))
    emit("HAC", 0.25 * (bev & car) + 0.12 * (bev & lcv), lambda n: 0.62 + gamma(2.0, 0.09, n), False, "Battery-electric instant torque", lambda i: area(i, 0.3))
    emit("HAC", 0.012 * (hgv | (k["cls"] == "Crew van (3.5t)")), lambda n: 0.72 + gamma(2.0, 0.10, n), False, "Loaded hill start / merge", lambda i: area(i, 0.5))
    # --- seatbelt
    emit("SBT", 0.012 * A_risk * np.where(A_agency, 1.6, 1.0) * np.select([car, hgv], [0.8, 0.7], 1.2), lambda n: 0.9 + gamma(2.0, 0.8, n), True,
         "Genuine breach", lambda i: area(i, 0.3))
    emit("SBT", 0.004 * np.ones(NA), lambda n: 0.9 + gamma(2.0, 0.5, n), False, "Seatbelt sensor fault (buckle switch)", lambda i: area(i))
    emit("SBT", 0.04 * (lcv | hgv), lambda n: 0.17 + gamma(1.3, 0.22, n), False, "Streetworks site shuttle (< 15 mph)", lambda i: area(i), 0.95)
    # --- possible collision
    emit("COL", 0.0008 * A_risk, lambda n: 0.95 + gamma(2.0, 0.30, n), True, "Genuine breach", lambda i: area(i, 0.4))
    emit("COL", 0.003 * np.where(rural, 1.8, 1.0), lambda n: 0.72 + gamma(2.0, 0.13, n), False, "Rural lane / pothole",
         lambda i: np.where(rng.random(len(i)) < 0.4, at_hot("Rural lane")(i), area(i)), 0.55)
    emit("COL", 0.012 * k["tipper"], lambda n: 0.72 + gamma(2.0, 0.12, n), False, "Tipper body / grab bucket shock", lambda i: area(i), 0.85)
    # --- drivers' hours (HGV): v1 used ignition-on time, so PTO work and engine-running breaks looked like driving
    emit("DHR", 0.012 * A_risk * hgv, lambda n: 1.0 + gamma(1.6, 0.06, n), True, "Genuine breach", lambda i: area(i, 0.5))
    emit("DHR", 0.16 * k["pto"] + 0.04 * (k["cls"] == "7.5t tipper"), lambda n: 1.0 + gamma(2.0, 0.08, n), False,
         "PTO / jetting time counted as driving", lambda i: area(i), 0.985)
    emit("DHR", 0.035 * hgv * (1 + (tm < 3)), lambda n: 1.0 + gamma(1.5, 0.05, n), False, "Break taken with engine running (cab heater)",
         lambda i: area(i), 0.985)
    # --- out-of-policy private use
    emit("PRV", 1.0 * STATE["prv_day"], lambda n: 1.0 + gamma(2.0, 0.6, n), True, "Genuine breach", lambda i: area(i))
    emit("PRV", cc * np.where(weekend, 0.9, 0.55), lambda n: 0.05 + gamma(1.5, 1.5, n), False, "Company car - private use permitted (BIK)",
         lambda i: area(i, 0.4), 0.999)
    emit("PRV", 0.8 * STATE["callout"], lambda n: 0.3 + gamma(2.0, 1.2, n), False, "On-call emergency callout (rota)",
         lambda i: np.where(rng.random(len(i)) < 0.3, at_gate(i), area(i, 0.3)), 0.995)
    emit("PRV", 0.04 * (lcv | hgv) * ~weekend, lambda n: 0.05 + gamma(1.0, 0.17, n), False, "Early start for planned job",
         lambda i: np.where(rng.random(len(i)) < 0.5, at_gate(i), area(i)))
    # --- idling
    coldf = np.clip((3 - tm) / 4, 0, 2) * (tm < 3)
    emit("IDL", 0.030 * A_risk, lambda n: 0.9 + gamma(2.0, 0.6, n), True, "Genuine breach", lambda i: area(i, 0.2))
    emit("IDL", 0.25 * k["pto"], lambda n: 0.6 + gamma(2.0, 0.35, n), False, "PTO in use (jetter / crane / grab)", lambda i: area(i), 0.95)
    emit("IDL", 0.07 * (k["cls"] == "Crew van (3.5t)") * (1 + 1.5 * coldf), lambda n: 0.9 + gamma(2.0, 0.35, n), False,
         "Welfare van heater / site power", lambda i: area(i))
    emit("IDL", 0.10 * coldf * ~bev, lambda n: 0.6 + gamma(2.0, 0.30, n), False, "Cold-start de-icing (< 3 C)",
         lambda i: np.where(rng.random(len(i)) < 0.6, at_gate(i), area(i)), 0.95)
    # --- EV departed with insufficient charge
    winter = np.isin(E.dates.month.values[ti], [11, 12, 1, 2, 3])
    emit("EVC", 1.0 * STATE["missed_charge"], lambda n: 1.0 + gamma(2.0, 0.15, n), True, "Genuine breach", lambda i: area(i))
    emit("EVC", 0.05 * bev * np.where(winter, 1.6, 1.0), lambda n: 0.80 + gamma(2.0, 0.045, n), False, "Short local jobs - range sufficient",
         lambda i: area(i))
    home = E.veh.home_charger.values[vi].astype(bool)
    emit("EVC", 0.035 * bev * home, lambda n: 1.0 + gamma(2.0, 0.2, n), False, "Home-charger state of charge not synced", lambda i: area(i), 0.96)


def dtc_masks(E):
    k = _masks(E)
    pt = E.cl.powertrain.values
    diesel = pt == "Diesel"
    return {"dvan": k["lcv"] & diesel, "diesel": diesel, "petrol": np.char.startswith(np.asarray(pt).astype(str), "Petrol"),
            "hybrid": np.isin(pt, ["Petrol PHEV", "Petrol hybrid"]), "all": np.ones(E.NA, bool), "ev": k["bev"], "car": k["car"],
            "hgv": k["hgv"], "pto": k["pto"]}


def dtc_adjust(E, code, lam):
    if code == "B1325":                         # 12 V auxiliary battery drain on one BEV model
        lam = lam * np.where(E.veh.make_model.values[E.vi] == "Kia EV6", 2.2, 1.0)
    return lam


def adjust_t1(E, cd, t1):
    grp = E.A_grp[cd.a.values]
    bev = E.cl.powertrain.values[cd.a.values] == "Electric"
    hbr, hac = cd.rule_id.values == "HBR", cd.rule_id.values == "HAC"
    t1[hbr & (grp == "LCV")] = 0.32 / 0.38
    t1[hbr & (grp == "HGV")] = 0.32 / 0.30            # v2 is MORE sensitive for HGVs
    t1[hac & bev] = 0.28 / 0.42
    return t1


def v2_thresholds(E, al, v2_thr):
    grp = E.A_grp[al.a.values]
    bev = E.cl.powertrain.values[al.a.values] == "Electric"
    v2_thr[(al.rule_id.values == "HBR") & (grp == "LCV")] = 0.38
    v2_thr[(al.rule_id.values == "HBR") & (grp == "HGV")] = 0.30
    v2_thr[(al.rule_id.values == "HAC") & bev] = 0.42
    return v2_thr


def alert_hours(E, al):
    rng, n = E.rng, len(al)
    ns, rid, gen = al.noise_source.values, al.rule_id.values, al.is_genuine.values
    hour = np.clip(rng.normal(11.5, 2.8, n), 6.0, 19.0)

    def put(mask, lo, hi, p=1.0, lo2=None, hi2=None):
        m = int(mask.sum())
        if m:
            a = rng.uniform(lo, hi, m)
            if lo2 is not None:
                a = np.where(rng.random(m) < p, a, rng.uniform(lo2, hi2, m))
            hour[mask] = a
    put(ns == "Company car - private use permitted (BIK)", 18.0, 23.5, 0.8, 5.0, 6.9)
    put(ns == "On-call emergency callout (rota)", 18.5, 23.99, 0.6, 0.0, 6.5)
    put(ns == "Early start for planned job", 5.5, 6.95)
    put((rid == "PRV") & gen, 18.5, 23.5, 0.75, 0.5, 5.5)
    put(ns == "Cold-start de-icing (< 3 C)", 5.5, 8.0)
    put(rid == "EVC", 6.5, 8.75)
    put(rid == "DHR", 10.5, 16.5)
    return hour


def severity(E, al, sev):
    sev[(al.rule_id.values == "SPD") & (al.metric_value.values >= 15)] = "High"
    sev[(al.rule_id.values == "ENG") & al.critical.values] = "High"
    return sev


def privacy(E, al, hour):
    rng, n = E.rng, len(al)
    ns, rid = al.noise_source.values, al.rule_id.values
    return (((ns == "Company car - private use permitted (BIK)") & (rng.random(n) < 0.85))
            | ((rid == "PRV") & al.is_genuine.values & (rng.random(n) < 0.25))
            | ((rid == "IDL") & (hour > 19.0) & (rng.random(n) < 0.3)))


def maint_items(E, i):
    veh = E.veh
    cls, grp, pt = veh.vehicle_class[i], veh.class_group[i], veh.powertrain[i]
    if grp == "HGV":
        items = [("Service", 365, 0.03), ("Annual HGV test (DVSA)", 365, 0.006), ("PMI (6-weekly safety inspection)", 42, 0.03),
                 ("Tachograph calibration (2-yearly)", 730, 0.012)]
    else:
        items = [("Service", 365, 0.03)] + ([("MOT", 365, 0.006)] if veh.model_year[i] <= 2023 else [])
    if cls == "26t crane / grab":
        items += [("LOLER crane / grab examination", 182, 0.035)]
    if cls == "18t jetter / tanker":
        items += [("PSSR pressure-system examination (jetter)", 365, 0.03)]
    if pt == "Electric":
        items += [("HV battery health check", 365, 0.02)]
    if cls == "Pool car (HEV)":
        items += [("Pool car weekly walkaround check", 7, 0.10)]
    return items


def extra_raw(E, wr):
    """Fleet asset register (fleet-management system extract) - the policy / BIK / charger feed PAR-25 relies on."""
    v = E.veh
    reg = pd.DataFrame({
        "vehicle_id": v.vehicle_id, "usage_policy": v.usage_policy, "fuel_type": v.fuel_type, "co2_gkm": v.co2_gkm,
        "electric_range_mi": v.electric_range_mi, "p11d_gbp": v.p11d_gbp, "list_price_gbp": v.list_price_gbp,
        "bik_rate": v.bik_rate, "home_charger": v.home_charger, "tacho_fitted": v.tacho_fitted, "on_call_eligible": v.on_call_eligible,
        "lease_end": v.lease_end})
    # inject: 9 vehicles missing from the register (new deliveries not yet keyed in)
    reg = reg.drop(reg.sample(9, random_state=4).index)
    wr(reg, "fleet_asset_register")


# =========================================================================== cleaner hooks (CT = clean_transform module)
def clean_vehicle(CT, veh):
    """Join the fleet asset register (policy, CO2, P11D, BIK, home charger) onto the vehicle dimension."""
    reg = CT.R("fleet_asset_register")
    m = veh.merge(reg, on="vehicle_id", how="left", indicator=True)
    miss = m._merge != "both"
    CT.dq("4 Vehicles", "Vehicles missing from the fleet asset register", miss.sum(),
          "policy inferred from vehicle class; BIK left blank; reported to the fleet administrator")
    cls = m.vehicle_class.astype(str)
    m.loc[miss, "usage_policy"] = np.where(cls[miss].str.startswith("Company car"), POLICY_CC,
                                           np.where(cls[miss] == "Pool car (HEV)", POLICY_POOL, POLICY_COM))
    m.loc[miss, "fuel_type"] = m.loc[miss, "powertrain"].map(FUEL_TYPE)
    m = m.drop(columns="_merge")
    for c in ("home_charger", "tacho_fitted", "on_call_eligible"):
        m[c] = m[c].fillna(False).astype(bool)
    cc = m.usage_policy == POLICY_CC
    m["bik_value_gbp"] = np.where(cc, (m.p11d_gbp * m.bik_rate).round(0), np.nan)
    m["class1a_nic_gbp"] = np.where(cc, (m.bik_value_gbp * CLASS1A_NIC).round(0), np.nan)
    m["bik_band"] = np.where(~cc | m.bik_rate.isna(), "Not a company car",
                             np.where(m.bik_rate <= 0.03, "3% (zero emission)",
                                      np.where(m.bik_rate <= 0.15, "6-15% (PHEV by electric range)",
                                               np.where(m.bik_rate <= 0.30, "16-30% (CO2 up to 129 g/km)", "31-37% (CO2 130+ g/km)"))))
    m["bik_band_order"] = m.bik_band.map({"3% (zero emission)": 1, "6-15% (PHEV by electric range)": 2, "16-30% (CO2 up to 129 g/km)": 3,
                                          "31-37% (CO2 130+ g/km)": 4, "Not a company car": 5})
    m["is_ev"] = (m.powertrain == "Electric").astype(int)
    m["lease_end"] = pd.to_datetime(m.lease_end)
    return m


def privacy_controls(df):
    df = df.copy()
    df.loc[df.control == "Private mode", "description"] = ("GPS withheld for company-car private journeys (BIK) and authorised personal use "
                                                          "outside working hours")
    df.loc[df.control == "Private mode", "evidence"] = "Company-car private-mode alerts shown as 'location suppressed'"
    extra = pd.DataFrame([(11, "Third-party feeds", "PAR-25 joins the fleet policy register, HR on-call rota (yes/no per driver-day only) and "
                           "tachograph driver-card activity; no HR detail beyond the rota flag is loaded", "In place",
                           "Data-sharing agreement DSA-07 with HR; tachograph data via the Geotab add-in")],
                         columns=df.columns)
    return pd.concat([df, extra], ignore_index=True)


# =========================================================================== EDA hook (X = eda_validate module)
def findings_extra(X, F):
    pre, post, ex, veh, tr, fault = X.pre, X.post, X.ex, X.veh, X.tr, X.fault
    PRE, POST = X.PRE, X.POST
    v = veh.set_index("vehicle_id")
    fp_pre = pre[pre.is_false_positive == 1]
    # noise in v1
    F["ccar_private_share_of_fp_pre"] = float((fp_pre.noise_source == "Company car - private use permitted (BIK)").mean())
    F["prv_fp_pre"] = F["fp_by_rule"]["PRV"]["pre"]
    F["dhr_fp_pre"] = F["fp_by_rule"]["DHR"]["pre"]
    F["dhr_pto_share_of_fp_pre"] = float((pre[(pre.rule_id == "DHR") & (pre.is_false_positive == 1)].noise_source
                                          == "PTO / jetting time counted as driving").mean())
    hac = pre[(pre.rule_id == "HAC") & (pre.is_false_positive == 1)]
    F["hac_pre_bev_share_of_fp"] = float((hac.vehicle_id.map(v.powertrain) == "Electric").mean())
    # what the policy-aware rules caught that v1 could not
    ndays = X.ndays
    vg = ex.vehicle_id.map(v.class_group)
    vc = ex.vehicle_id.map(v.vehicle_class)
    lim = vc.isin(["Crew van (3.5t)", "Electric van", "7.5t tipper", "18t jetter / tanker", "26t crane / grab"])
    spd = ex[(ex.rule_id == "SPD") & (ex.is_genuine == 1)]
    F["spd_genuine_per_day"] = {p: float((spd.rule_period == p).sum() / ndays[p]) for p in (PRE, POST)}
    F["spd_genuine_lift"] = F["spd_genuine_per_day"][POST] / F["spd_genuine_per_day"][PRE] - 1
    sl = ex[(ex.rule_id == "SPD") & (ex.is_genuine == 1) & lim]
    F["spd_classlimit_lift"] = float(((sl.rule_period == POST).sum() / ndays[POST]) / ((sl.rule_period == PRE).sum() / ndays[PRE]) - 1)
    hgv_days = tr[(tr.is_active == 1)].vehicle_id.map(v.class_group).eq("HGV")
    hd = tr[tr.is_active == 1][hgv_days.values].groupby("rule_period").size()
    dhr = ex[(ex.rule_id == "DHR") & (ex.is_genuine == 1)].groupby("rule_period").size()
    F["dhr_infringements_per_1k_hgv_days"] = {p: float(dhr.get(p, 0) / hd.get(p, 1) * 1000) for p in (PRE, POST)}
    F["dhr_alerts_per_1k_hgv_days"] = {p: float(ex[(ex.rule_id == "DHR") & (ex.rule_period == p)].shape[0] / hd.get(p, 1) * 1000) for p in (PRE, POST)}
    # private use
    prv_g = ex[(ex.rule_id == "PRV") & (ex.is_genuine == 1)]
    F["prv_genuine"] = int(len(prv_g))
    F["pool_cars_with_private_use"] = int(prv_g[prv_g.vehicle_id.map(v.vehicle_class) == "Pool car (HEV)"].vehicle_id.nunique())
    F["pool_cars"] = int((veh.vehicle_class == "Pool car (HEV)").sum())
    F["vans_with_private_use"] = int(prv_g[prv_g.vehicle_id.map(v.class_group) == "LCV"].vehicle_id.nunique())
    t = tr.merge(veh[["vehicle_id", "vehicle_class", "class_group", "powertrain", "usage_policy"]], on="vehicle_id")
    cct = t[t.usage_policy == POLICY_CC]
    F["ccar_private_mile_share"] = float(cct.private_mi.sum() / cct.distance_mi.sum())
    wd = t[t.is_working_day]
    F["utilisation_by_group"] = wd.groupby("class_group").is_active.mean().round(4).to_dict()
    F["pool_utilisation"] = float(wd[wd.vehicle_class == "Pool car (HEV)"].is_active.mean())
    F["on_call_days"] = int(t.on_call_day.sum())
    # EV & energy
    last = t[t.date == t.date.max()]
    F["ev_share_fleet"] = float((last.powertrain == "Electric").mean())
    F["ev_share_cars"] = float((last[last.class_group == "Car"].powertrain == "Electric").mean())
    F["ev_share_vans"] = float((last[last.class_group == "LCV"].powertrain == "Electric").mean())
    F["ev_share_miles"] = float(t[t.powertrain == "Electric"].distance_mi.sum() / t.distance_mi.sum())
    kh, kd, kp = t.charge_home_kwh.sum(), t.charge_depot_kwh.sum(), t.charge_public_kwh.sum()
    F["charge_kwh_total"] = float(kh + kd + kp)
    F["charge_mix"] = {"Home": float(kh / (kh + kd + kp)), "Depot": float(kd / (kh + kd + kp)), "Public": float(kp / (kh + kd + kp))}
    F["charge_cost"] = float(t.charge_cost_gbp.sum())
    F["public_share_of_charge_cost"] = float(kp * 0.69 / t.charge_cost_gbp.sum())
    F["charge_gbp_per_kwh"] = float(t.charge_cost_gbp.sum() / (kh + kd + kp))
    ev = t[t.powertrain == "Electric"]
    F["ev_pence_per_mile"] = float(ev.charge_cost_gbp.sum() / ev.distance_mi.sum() * 100)
    dz = t[t.powertrain == "Diesel"]
    F["diesel_van_pence_per_mile"] = float(dz[dz.class_group == "LCV"].fuel_cost_gbp.sum() / dz[dz.class_group == "LCV"].distance_mi.sum() * 100)
    win = t.date.dt.month.isin([12, 1, 2])
    F["public_charge_share_winter"] = float(t[win].charge_public_kwh.sum() / (t[win][["charge_home_kwh", "charge_depot_kwh", "charge_public_kwh"]].sum().sum()))
    F["public_charge_share_summer"] = float(t[t.date.dt.month.isin([6, 7, 8])].charge_public_kwh.sum()
                                            / t[t.date.dt.month.isin([6, 7, 8])][["charge_home_kwh", "charge_depot_kwh", "charge_public_kwh"]].sum().sum())
    F["evc_genuine"] = int(((ex.rule_id == "EVC") & (ex.is_genuine == 1)).sum())
    ph = t[t.powertrain == "Petrol PHEV"]
    F["phev_real_mpg"] = float(ph.distance_mi.sum() / (ph.fuel_l.sum() / 4.54609))
    # company cars / BIK (fleet at the data cut-off)
    cc = veh[(veh.usage_policy == POLICY_CC) & (veh.status == "Active")]
    F["company_cars"] = int(len(cc))
    F["bik_value_total"] = float(cc.bik_value_gbp.sum())
    F["class1a_nic_total"] = float(cc.class1a_nic_gbp.sum())
    F["avg_bik_rate_by_fuel"] = cc.groupby("fuel_type").bik_rate.mean().round(4).to_dict()
    F["avg_class1a_by_fuel"] = cc.groupby("fuel_type").class1a_nic_gbp.mean().round(0).to_dict()
    F["avg_bik_tax_40_by_fuel"] = (cc.groupby("fuel_type").bik_value_gbp.mean() * 0.40).round(0).to_dict()
    # safety by vehicle group
    eg = ex.assign(g=vg).groupby("g").is_genuine.sum()
    mg = t.groupby("class_group").distance_mi.sum()
    F["genuine_per_1k_mi_by_group"] = {k_: float(eg.get(k_, 0) / mg[k_] * 1000) for k_ in mg.index}
    # residual noise after PAR-25
    fq = post[post.is_false_positive == 1].noise_source.value_counts()
    F["welfare_heater_share_of_fp_post"] = float(fq.get("Welfare van heater / site power", 0) / fq.sum())
    F["idl_fp_post"] = F["fp_by_rule"]["IDL"]["post"]
    F["crew_vans"] = int((veh.vehicle_class == "Crew van (3.5t)").sum())
    F["completeness_rural"] = float(tr[tr.depot_id.isin(["HER", "WRX", "SHR"]) & (tr.is_active == 1)].pipe(
        lambda x: x.gps_records_received.sum() / x.gps_records_expected.sum()))
    F["completeness_post_fw"] = float(X.cm[X.cm.index >= "2025-12-01"].mean())
    F["completeness_pre_fw"] = float(X.cm[X.cm.index < "2025-10-01"].mean())
    F["aftertreatment_share"] = float((fault.system == "Aftertreatment").mean())
    F["ev_dtc_share"] = float(fault.dtc_code.isin(["B1325", "P0AA6", "P1E00"]).mean())
    F["pto_fault_share_hgv"] = float(fault[fault.class_group == "HGV"].system.eq("PTO / body").mean())


# ============================================================ Power BI: profile measures (display folder "7 Fleet mix & EV")
def extra_measures(m, fm):
    PCT1, GBP0, INT, DEC1, DEC2 = fm["PCT1"], fm["GBP0"], fm["INT"], fm["DEC1"], fm["DEC2"]
    F = "7 Fleet mix & EV"
    cc = f'dim_vehicle[usage_policy] = "{POLICY_CC}"'
    m(F, "EV Fleet (latest day)", "CALCULATE ( [Fleet Size (latest day)], dim_vehicle[is_ev] = 1 )", INT, "Battery-electric vehicles in service on the last day in context")
    m(F, "EV Share of Fleet %", "DIVIDE ( [EV Fleet (latest day)], [Fleet Size (latest day)] )", PCT1, "BEVs / vehicles in service (last day in context)")
    m(F, "EV Miles", "CALCULATE ( [Miles], dim_vehicle[is_ev] = 1 )", INT)
    m(F, "EV Share of Miles %", "DIVIDE ( [EV Miles], [Miles] )", PCT1)
    m(F, "Private Miles", "SUM ( fact_trip_daily[private_mi] )", INT, "Company-car private mileage plus authorised on-call home starts")
    m(F, "Business Miles", "SUM ( fact_trip_daily[business_mi] )", INT)
    m(F, "Private Mile Share %", "DIVIDE ( [Private Miles], [Miles] )", PCT1)
    m(F, "Company-Car Private Share %", f"CALCULATE ( [Private Mile Share %], {cc} )", PCT1,
      "Private share of company-car miles (drives the BIK policy and the private-mode GPS rule)")
    m(F, "Charge Home kWh", "SUM ( fact_trip_daily[charge_home_kwh] )", INT)
    m(F, "Charge Depot kWh", "SUM ( fact_trip_daily[charge_depot_kwh] )", INT)
    m(F, "Charge Public kWh", "SUM ( fact_trip_daily[charge_public_kwh] )", INT)
    m(F, "Charge kWh", "[Charge Home kWh] + [Charge Depot kWh] + [Charge Public kWh]", INT)
    m(F, "Charging Cost", "SUM ( fact_trip_daily[charge_cost_gbp] )", GBP0,
      f"Home {TARIFF_GBP_PER_KWH['home'] * 100:.1f}p, depot {TARIFF_GBP_PER_KWH['depot'] * 100:.1f}p, public {TARIFF_GBP_PER_KWH['public'] * 100:.0f}p per kWh (ex-VAT, illustrative)")
    m(F, "Charge GBP per kWh", "DIVIDE ( [Charging Cost], [Charge kWh] )", "\u00a3#,0.000")
    m(F, "Public Share of Charging Cost %", f"DIVIDE ( [Charge Public kWh] * {TARIFF_GBP_PER_KWH['public']}, [Charging Cost] )", PCT1)
    m(F, "Public Share of kWh %", "DIVIDE ( [Charge Public kWh], [Charge kWh] )", PCT1)
    m(F, "EV Pence per Mile", "DIVIDE ( CALCULATE ( [Charging Cost], dim_vehicle[is_ev] = 1 ), [EV Miles] ) * 100", DEC1, "BEV charging cost per mile (pence)")
    m(F, "Diesel Van Pence per Mile", """
DIVIDE (
    CALCULATE ( [Fuel Cost], dim_vehicle[powertrain] = "Diesel", dim_vehicle[class_group] = "LCV" ),
    CALCULATE ( [Miles], dim_vehicle[powertrain] = "Diesel", dim_vehicle[class_group] = "LCV" )
) * 100""", DEC1, "Diesel van fuel cost per mile (pence, bunkered ex-VAT)")
    m(F, "PHEV Real-World MPG", f"""
DIVIDE ( CALCULATE ( [Miles], dim_vehicle[fuel_type] = "PHEV" ), CALCULATE ( [Fuel Litres], dim_vehicle[fuel_type] = "PHEV" ) / 4.54609 )""", DEC1,
      "Miles per UK gallon actually achieved by plug-in hybrids (official WLTP figures are 150+ mpg)")
    act_cc = f'FILTER ( dim_vehicle, {cc} && dim_vehicle[status] = "Active" )'
    m(F, "Company Cars (active)", f"COUNTROWS ( {act_cc} )", INT, "Fleet register snapshot at the data cut-off")
    m(F, "BIK Value (annual)", f"SUMX ( {act_cc}, dim_vehicle[bik_value_gbp] )", GBP0, "P11D value x HMRC 2025/26 appropriate percentage (illustrative)")
    m(F, "Class 1A NIC (annual)", f"SUMX ( {act_cc}, dim_vehicle[class1a_nic_gbp] )", GBP0, f"Employer Class 1A NIC at {CLASS1A_NIC:.0%} of the BIK value")
    m(F, "Avg Class 1A per Company Car", f"AVERAGEX ( {act_cc}, dim_vehicle[class1a_nic_gbp] )", GBP0,
      "Average over active company cars with a register record (cars missing from the register have no BIK value)")
    m(F, "Avg BIK Rate %", f"AVERAGEX ( {act_cc}, dim_vehicle[bik_rate] )", PCT1)
    m(F, "Pool Car Utilisation %", f'CALCULATE ( [Utilisation %], dim_vehicle[usage_policy] = "{POLICY_POOL}" )', PCT1)
    m(F, "Pool Cars with Private Use", f"""
CALCULATE ( DISTINCTCOUNT ( fact_exception[vehicle_id] ), fact_exception[is_genuine] = 1, dim_rule[rule_id] = "PRV",
            dim_vehicle[usage_policy] = "{POLICY_POOL}" )""", INT, "Pool cars with a confirmed private journey - at risk of losing the HMRC pool-car exemption")
    m(F, "HGV Active Days", 'CALCULATE ( [Active Vehicle-Days], dim_vehicle[class_group] = "HGV" )', INT)
    m(F, "DHR Infringements per 1k HGV-Days", """
DIVIDE ( CALCULATE ( [Genuine Breaches], dim_rule[rule_id] = "DHR" ), [HGV Active Days] / 1000 )""", DEC1,
      "Confirmed drivers' hours / tachograph infringements per 1,000 active HGV days")
    m(F, "DHR Alerts per 1k HGV-Days", 'DIVIDE ( CALCULATE ( [Alerts Raised], dim_rule[rule_id] = "DHR" ), [HGV Active Days] / 1000 )', DEC1)
    m(F, "Missed-Charge Events", 'CALCULATE ( [Genuine Breaches], dim_rule[rule_id] = "EVC" )', INT,
      "EVs that left on a job with insufficient charge (confirmed)")
    m(F, "On-Call Days", "SUM ( fact_trip_daily[on_call_day] )", INT)
    m(F, "EV Label", """ FORMAT ( [EV Share of Miles %], "0%" ) & " of miles electric" """)
    m(F, "Charge Label", """ FORMAT ( [Public Share of Charging Cost %], "0%" ) & " of charging spend is public" """)
    m(F, "EV Cost Label", """ "vs " & FORMAT ( [Diesel Van Pence per Mile], "0.0" ) & "p diesel van" """)
    m(F, "BIK Label", """ FORMAT ( [Company Cars (active)], "#,0" ) & " company cars" """)
    m(F, "DHR Label", """ "Alerts: " & FORMAT ( [DHR Alerts per 1k HGV-Days], "#,0" ) & " per 1k HGV-days" """)
    m(F, "Private Use Label", """ FORMAT ( [Pool Cars with Private Use], "0" ) & " pool cars with private use" """)


# ============================================================ Tableau: profile data sources
def tableau_extra(K):
    """Extra flat tables for the mixed fleet (called at the end of build_tableau_data.py with that module as K)."""
    import pandas as pd
    np_ = np
    vx = K.rd("dim_vehicle", usecols=["vehicle_id", "usage_policy", "fuel_type", "is_ev"])
    tr = K.tr.merge(vx, on="vehicle_id", how="left")
    tr["hgv_active"] = ((tr["class_group"] == "HGV") & (tr["is_active"] == 1)).astype(int)
    tr["ev_last"] = tr["last_day"] * tr["is_ev"].fillna(0).astype(int)
    tr["ev_mi"] = np_.where(tr["is_ev"] == 1, tr["distance_mi"], 0)
    tr["ev_cost"] = np_.where(tr["is_ev"] == 1, tr["charge_cost_gbp"], 0)
    lcvd = (tr["powertrain"] == "Diesel") & (tr["class_group"] == "LCV")
    tr["dv_mi"] = np_.where(lcvd, tr["distance_mi"], 0)
    tr["dv_cost"] = np_.where(lcvd, tr["fuel_cost_gbp"], 0)
    tr["ph_mi"] = np_.where(tr["fuel_type"] == "PHEV", tr["distance_mi"], 0)
    tr["ph_l"] = np_.where(tr["fuel_type"] == "PHEV", tr["fuel_l"], 0)
    k = ["year_month", "year", "rule_period", "depot_name", "vehicle_class", "class_group", "powertrain", "usage_policy", "fuel_type"]
    fm = tr.groupby(k, as_index=False).agg(
        vd=("vehicle_id", "size"), vl=("last_day", "sum"), evl=("ev_last", "sum"),
        wdd=("wd_days", "sum"), wda=("wd_active", "sum"), mi=("distance_mi", "sum"), pmi=("private_mi", "sum"), bmi=("business_mi", "sum"),
        hk=("charge_home_kwh", "sum"), dk=("charge_depot_kwh", "sum"), pk=("charge_public_kwh", "sum"), cc=("charge_cost_gbp", "sum"),
        evm=("ev_mi", "sum"), evc=("ev_cost", "sum"), dvm=("dv_mi", "sum"), dvc=("dv_cost", "sum"), phm=("ph_mi", "sum"), phl=("ph_l", "sum"),
        hgd=("hgv_active", "sum"), oc=("on_call_day", "sum"))
    ex = K.ex.merge(vx[["vehicle_id", "usage_policy", "fuel_type"]], on="vehicle_id", how="left")
    for rid in ("DHR", "PRV", "EVC"):
        ex["g_" + rid] = ((ex.rule_id == rid) & (ex.is_genuine == 1)).astype(int)
        ex["a_" + rid] = (ex.rule_id == rid).astype(int)
    eg = ex.groupby(k, as_index=False)[["g_DHR", "a_DHR", "g_PRV", "a_PRV", "g_EVC"]].sum()
    fm = fm.merge(eg, on=k, how="left").fillna({c: 0 for c in ["g_DHR", "a_DHR", "g_PRV", "a_PRV", "g_EVC"]})
    K.save(fm.rename(columns={**K.REN, "usage_policy": "Usage Policy", "fuel_type": "Fuel Type", "vd": "Mix Vehicle Days",
                              "vl": "Mix Vehicles Last Day", "evl": "Ev Vehicles Last Day", "wdd": "Mix Working Vehicle Days",
                              "wda": "Mix Working Active Days", "mi": "Mix Miles", "pmi": "Private Miles", "bmi": "Business Miles",
                              "hk": "Charge Home Kwh", "dk": "Charge Depot Kwh", "pk": "Charge Public Kwh", "cc": "Charge Cost Gbp",
                              "evm": "Ev Miles", "evc": "Ev Charge Cost Gbp", "dvm": "Diesel Van Miles", "dvc": "Diesel Van Fuel Cost Gbp",
                              "phm": "Phev Miles", "phl": "Phev Litres", "hgd": "Hgv Active Days", "oc": "On Call Days",
                              "g_DHR": "Dhr Infringements", "a_DHR": "Dhr Alerts", "g_PRV": "Private Use Confirmed", "a_PRV": "Private Use Alerts",
                              "g_EVC": "Missed Charge Events"}), "tb_fleet_mix_monthly")
    # charging long (location as a dimension -> stacked bars)
    ck = ["year_month", "year", "rule_period", "depot_name", "vehicle_class", "class_group"]
    cg = tr[tr[["charge_home_kwh", "charge_depot_kwh", "charge_public_kwh"]].sum(axis=1) > 0].groupby(ck, as_index=False)[
        ["charge_home_kwh", "charge_depot_kwh", "charge_public_kwh"]].sum()
    cl = cg.melt(id_vars=ck, var_name="Charge Location", value_name="Charge Kwh")
    cl["Charge Location"] = cl["Charge Location"].map({"charge_home_kwh": "Home", "charge_depot_kwh": "Depot", "charge_public_kwh": "Public"})
    cl["Charge Spend Gbp"] = cl["Charge Kwh"] * cl["Charge Location"].map({"Home": TARIFF_GBP_PER_KWH["home"], "Depot": TARIFF_GBP_PER_KWH["depot"],
                                                                         "Public": TARIFF_GBP_PER_KWH["public"]})
    K.save(cl.rename(columns=K.REN), "tb_charging_long")
    # company-car tax snapshot (active company cars at the cut-off)
    vv = K.rd("dim_vehicle")
    vv = vv[(vv.usage_policy == POLICY_CC) & (vv.status == "Active")].merge(K.depot[["depot_id", "depot_name"]], on="depot_id")
    cc_ = vv.groupby(["depot_name", "vehicle_class", "fuel_type", "bik_band"], as_index=False).agg(
        n=("vehicle_id", "size"), nt=("class1a_nic_gbp", "count"), p11d=("p11d_gbp", "sum"), bik=("bik_value_gbp", "sum"),
        nic=("class1a_nic_gbp", "sum"))
    K.save(cc_.rename(columns={"depot_name": "Depot", "vehicle_class": "Vehicle Class", "fuel_type": "Fuel Type", "bik_band": "Bik Band",
                               "n": "Company Cars", "nt": "Taxed Company Cars", "p11d": "P11d Value Gbp", "bik": "Bik Value Gbp", "nic": "Class1a Nic Gbp"}), "tb_company_cars")
