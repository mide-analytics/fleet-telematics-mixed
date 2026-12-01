"""Profile "logistics" - Project 6 Option B: Veltara Logistics, a UK parcel & pallet delivery fleet (vans + HGVs).

Holds everything that is specific to this fleet: company, depots, vehicle classes, the ten exception rules and the
rule-set change RS-2026.1, the noise sources each rule suffers from, fault codes, and the generator hooks that turn
those into candidate detections. The engine (scripts/generate_data.py), the cleaner and the BI builders are shared
with the other profile(s); select one with FLEET_PROFILE.  SYNTHETIC DATA - Veltara Logistics is fictional.
"""
import numpy as np
import pandas as pd

# Ten Geotab-style exception rules. v1 = live at the start of the period, v2 = rule-set change "RS-2026.1".
# ratio t1 = v1 threshold / v2 threshold (v1 fires on candidates with metric/v2_threshold >= t1).
RULES = [
    # id,   name,                         category,        sev,   unit,          v1 thr, v2 thr, t1,   safety weight
    ("SPD", "Speeding over posted limit", "Driver safety", "Medium", "mph over limit", 3.0, 6.0, 0.50, 1.0),
    ("HBR", "Harsh braking",              "Driver safety", "Medium", "g (decel)",     0.30, 0.40, 0.75, 0.8),
    ("HAC", "Harsh acceleration",         "Driver safety", "Medium", "g (accel)",     0.28, 0.33, 0.85, 0.5),
    ("HCO", "Harsh cornering",            "Driver safety", "Medium", "g (lateral)",   0.30, 0.35, 0.86, 0.6),
    ("SBT", "Seatbelt unbuckled in motion", "Driver safety", "High", "seconds",       5.0, 30.0, 0.17, 1.2),
    ("COL", "Possible collision",         "Incident",      "High",   "g (impact)",    1.8, 2.5, 0.72, 3.0),
    ("IDL", "Excessive idling",           "Efficiency",    "Low",    "minutes",       3.0, 5.0, 0.60, 0.0),
    ("AFH", "After-hours vehicle use",    "Compliance",    "Low",    "minutes outside window", 1.0, 15.0, 0.07, 0.0),
    ("UNP", "Device unplugged / tamper",  "Asset & data",  "High",   "minutes unplugged", 1.0, 10.0, 0.10, 0.0),
    ("ENG", "Engine fault (MIL on)",      "Vehicle health", "Medium", "occurrences in 24h", 1.0, 2.0, 0.50, 0.0),
]
RULE_LOGIC = {
    "SPD": ("Speed >= posted limit + 3 mph for 10 s; single speed map", "Speed >= posted limit + 6 mph (approx. 10% + 2) for 20 s; corrected speed map, 9 mis-mapped segments excluded"),
    "HBR": ("Deceleration >= 0.30 g, all vehicle classes", "LCV >= 0.40 g, rigid/artic >= 0.30 g, >= 0.5 s; speed-hump geofences at depot gates exempt"),
    "HAC": ("Acceleration >= 0.28 g, all powertrains", "Diesel >= 0.33 g; electric vans >= 0.40 g (instant torque)"),
    "HCO": ("Lateral >= 0.30 g", "Lateral >= 0.35 g"),
    "SBT": ("Unbuckled for 5 s at any speed", "Unbuckled for 30 s above 10 mph (multi-drop yard moves exempt)"),
    "COL": ("Impact >= 1.8 g", "Impact >= 2.5 g with speed drop >= 10 mph within 2 s (pothole / tail-lift filter)"),
    "IDL": ("Idling >= 3 min", "Idling >= 5 min; exempt when PTO / tail-lift active or first 10 min below 3 C (de-icing)"),
    "AFH": ("Any movement outside 06:00-19:00 Mon-Fri", "Outside the depot's rostered shift calendar for >= 15 min (night trunking and Saturday rounds authorised)"),
    "UNP": ("Device power loss >= 1 min", "Power loss >= 10 min; suppressed when the vehicle has an open workshop work order"),
    "ENG": ("Any MIL-on fault", "MIL-on fault seen >= 2 times in 24 h, or any high / critical severity fault"),
}

PROFILE = {
    "company": "Veltara Logistics",
    "short": "Veltara",
    "project_slug": "fleet-telematics-logistics",
    "file_stem": "VeltaraFleetTelematics",
    "start": "2024-11-01",
    "end": "2026-10-31",
    "rule_change_date": "2026-02-02",      # RS-2026.1 fleet-wide go-live
    "pilot_date": "2025-12-01",            # RS-2026.1 pilot at two depots
    "firmware_campaign": ("2026-05-18", "2026-07-10"),
    "n_vehicles": 1240,
    "drivers_per_vehicle": 1.15,
    # depot_id, name, region, nation, lat, lon, share of fleet, operating pattern, pilot, climate offset C, signal factor
    "depots": [
        ("NBY", "Newbury (HQ)",              "South East",        "England",  51.4010, -1.3230, 0.09, "Day",  True,  0.0, 1.0),
        ("DIR", "Daventry DIRFT hub",        "East Midlands",     "England",  52.2930, -1.1620, 0.11, "24/7", False, -0.6, 1.0),
        ("AVM", "Avonmouth (Bristol)",       "South West",        "England",  51.5030, -2.6990, 0.09, "24/7", False, 0.4, 1.0),
        ("THR", "Thurrock (Essex)",          "East of England",   "England",  51.4790,  0.3290, 0.09, "24/7", False, 0.6, 1.0),
        ("HAY", "Hayes (West London)",       "London",            "England",  51.5040, -0.4210, 0.10, "Day",  False, 1.0, 1.0),
        ("BHM", "Birmingham (Castle Bromwich)", "West Midlands",  "England",  52.5070, -1.7880, 0.09, "Day",  False, -0.3, 1.0),
        ("MAN", "Manchester (Trafford Park)", "North West",       "England",  53.4680, -2.3240, 0.09, "Day",  False, -0.5, 1.1),
        ("LDS", "Leeds (Stourton)",          "Yorkshire and The Humber", "England", 53.7700, -1.5230, 0.07, "Day", False, -1.2, 1.1),
        ("DON", "Doncaster iPort",           "Yorkshire and The Humber", "England", 53.4820, -1.0990, 0.07, "24/7", False, -1.0, 1.0),
        ("GLA", "Glasgow (Eurocentral)",     "Scotland",          "Scotland", 55.8330, -3.9790, 0.07, "Day",  False, -2.0, 1.6),
        ("SOU", "Southampton",               "South East",        "England",  50.9200, -1.4300, 0.07, "Day",  True,  0.8, 1.0),
        ("CDF", "Cardiff",                   "Wales",             "Wales",    51.4820, -3.1790, 0.06, "Day",  False, 0.2, 1.5),
    ],
    # class, group, share, powertrain, (make/model choices), mpg (UK) or mi/kWh for electric, miles/day, avg mph, idle L/h, stops/day
    "classes": [
        ("Small van",              "LCV", 0.18, "Diesel",   ["Ford Transit Connect", "Vauxhall Combo Cargo", "Citroen Berlingo"], 45.0, 78, 17, 0.6, 85),
        ("Large van (3.5t)",       "LCV", 0.52, "Diesel",   ["Ford Transit 350", "Mercedes-Benz Sprinter 314", "Renault Master"], 31.0, 104, 19, 0.8, 70),
        ("Electric van",           "LCV", 0.10, "Electric", ["Ford E-Transit", "Vauxhall Vivaro Electric", "Mercedes-Benz eSprinter"], 2.4, 82, 17, 0.0, 75),
        ("7.5t rigid",             "HGV", 0.10, "Diesel",   ["DAF LF 180", "Isuzu Forward N75", "Volvo FL"], 17.5, 128, 26, 1.2, 14),
        ("18t rigid",              "HGV", 0.07, "Diesel",   ["DAF CF 18t", "Scania P280", "Volvo FE"], 11.0, 158, 30, 1.6, 9),
        ("44t artic tractor",      "HGV", 0.03, "Diesel",   ["DAF XF 480", "Volvo FH 460", "Scania R450"], 8.6, 285, 44, 2.2, 3),
    ],
    # Known false-positive hotspots (noise sources). kind: mis-mapped speed segment / depot gate (speed humps) / junction / roundabout
    "hotspots": [
        ("NBY", "A34 Chieveley interchange slip (map 30, actual 70)", "Mis-mapped speed segment", 51.4440, -1.3110),
        ("NBY", "A339 Newbury ring road (expired 40 roadworks limit)", "Mis-mapped speed segment", 51.3960, -1.3190),
        ("NBY", "A4 / Hambridge Road lights, Newbury", "Junction", 51.3990, -1.3010),
        ("DIR", "A5 / DIRFT Central Avenue link (map 30, actual 50)", "Mis-mapped speed segment", 52.3030, -1.1720),
        ("DIR", "M1 J18 / A428 Crick roundabout", "Roundabout", 52.3480, -1.1410),
        ("AVM", "M5 J18 Avonmouth Way slip (map 30, actual 50)", "Mis-mapped speed segment", 51.5010, -2.6820),
        ("AVM", "Avonmouth Way / Kings Weston Lane roundabout", "Roundabout", 51.4980, -2.6750),
        ("THR", "A13 / A1089 Lakeside approach (map 40, actual 70)", "Mis-mapped speed segment", 51.4870, 0.2930),
        ("THR", "A1306 Arterial Road lights, West Thurrock", "Junction", 51.4820, 0.2750),
        ("HAY", "A312 / A4020 Hayes bypass junction", "Junction", 51.5110, -0.4040),
        ("HAY", "Bulls Bridge roundabout, Hayes", "Roundabout", 51.4980, -0.3980),
        ("BHM", "A452 Chester Road / Fort Parkway lights", "Junction", 52.5090, -1.8020),
        ("MAN", "M60 J9 Parkway link (map 30, actual 50)", "Mis-mapped speed segment", 53.4650, -2.3370),
        ("MAN", "Trafford Park Road / Westinghouse Road", "Junction", 53.4710, -2.3140),
        ("LDS", "M621 J7 Stourton link (map 30, actual 60)", "Mis-mapped speed segment", 53.7710, -1.5310),
        ("DON", "A638 / iPort Avenue roundabout", "Roundabout", 53.4790, -1.0900),
        ("GLA", "M8 J9 Easterhouse spur (map 30, actual 70)", "Mis-mapped speed segment", 55.8590, -4.0500),
        ("GLA", "A8 / Eurocentral Maxim roundabout", "Roundabout", 55.8350, -3.9700),
        ("SOU", "M271 / A35 Redbridge roundabout", "Roundabout", 50.9240, -1.4710),
        ("CDF", "A4232 / Leckwith Road junction", "Junction", 51.4720, -3.2010),
    ],
    # analyst team: reviews the whole team can complete per working day (Mon-Fri 08:00-17:30)
    "analyst_capacity_per_day": 880,
    "sla_hours": {"High": 4, "Medium": 24, "Low": 72},
}

PROFILE.update({
    "pbi_footer": ("SYNTHETIC DATA - Veltara Logistics is a fictional UK logistics & delivery operator. Telematics records are generated in the shape of "
              "Geotab (MyGeotab) exports; CO2 uses DESNZ 2024 conversion factors. Driver identities are pseudonymised (DRV- keys)."),
    "tableau_footer": ("SYNTHETIC DATA - Veltara Logistics is a fictional UK logistics & delivery operator. Records are generated in the shape of "
              "Geotab (MyGeotab) exports; CO2e uses DESNZ 2024 factors. Drivers are pseudonymised (DRV- keys)."),
    "vehicle_prefix": "VLT",
    "hr_salt": "veltara-hr-2024",
    "agency_share": 0.18,
    "shift_probs": {"24/7": [.25, .45, .15, .15], "Day": [.35, .55, .10, 0]},
    "cold_snaps": [("2025-01-06", 10, -5.5), ("2025-02-17", 6, -3.0), ("2025-11-24", 7, -4.0), ("2026-01-05", 12, -6.0), ("2026-02-23", 5, -3.0)],
    "wet_depots": ["GLA", "CDF", "MAN"],
    "urban_depots": ["HAY", "BHM", "MAN"],
    "poor_maint_depots": ["CDF", "GLA"],
    "harness": ("LCV", 7, 4),                  # (class group, devices with a loose OBD harness, how many get fixed)
    "idle_share": {"HGV": 0.17},               # idle share of drive time by class group (default 0.11)
    "unassigned_rate": {"HGV": 0.012},         # share of trip days without a driver ID key (default 0.022)
    "mwy_groups": ["HGV"],                     # class groups that log events on motorway corridors
    "dup_p": (0.17, 0.035),                    # duplicate re-raise probability (v1, v2 with 5-min de-dup)
    "group_rule": ("rigid|artic", "HGV", "LCV"),   # vehicle_class regex -> class group in the cleaner
    "groups": ["LCV", "HGV"],
    "firmware": ("41.2", "43.1"),
    "pilot_scope": "Pilot (NBY, SOU)",
    "pilot_label": "Pilot depots (NBY, SOU)",
    "change_tickets": ("CHG-2611", "CHG-2624"),
    "ruleset": "RS-2026.1",
    "gate_label": "depot gate & yard (speed humps)",
    "gate_reason": "Speed humps / yard manoeuvres",
    "area_label": "delivery area",
    "area_type": "Delivery area",
    "hotspot_reasons": {"Mis-mapped speed segment": "Mis-mapped speed limit", "Junction": "Junction stop-start", "Roundabout": "Roundabout geometry"},
    "corridors": [("M1 J15-J19 corridor", 52.30, -1.05, "DIR"), ("M4 J12-J15 corridor", 51.48, -1.45, "NBY"), ("M5 J15-J19 corridor", 51.55, -2.60, "AVM"),
                  ("M6 J4-J10 corridor", 52.55, -1.95, "BHM"), ("M62 J26-J29 corridor", 53.72, -1.60, "LDS"), ("M25 J28-J31 corridor", 51.55, 0.25, "THR"),
                  ("M40 J8-J10 corridor", 51.80, -1.15, "NBY"), ("A1(M) J34-J38 corridor", 53.50, -1.15, "DON"), ("M74 / M73 corridor", 55.80, -4.05, "GLA"),
                  ("M3 J9-J13 corridor", 51.00, -1.33, "SOU"), ("M4 J28-J33 corridor", 51.52, -3.10, "CDF"), ("M60 / M62 J12-J18 corridor", 53.52, -2.30, "MAN"),
                  ("M4 J3-J5 / A312 corridor", 51.488, -0.385, "HAY")],
    "model_title": "Veltara Fleet Telematics",
    "theme_src": "veltara_fortune500_theme.json",
    "theme_file": "VeltaraFortune500.json",
    "extra_tables": [],
    "extra_rels": [],
})

# per-rule "<label> per 1k mi" DAX measures and the Tableau safety-event columns
RATE_MEASURES = [("SPD", "Speeding"), ("HBR", "Harsh Braking"), ("HAC", "Harsh Acceleration"), ("HCO", "Harsh Cornering"), ("SBT", "Seatbelt"), ("IDL", "Idling")]
SAFETY_EVENTS = [("SPD", "Speeding Events", "Speeding"), ("HBR", "Harsh Braking Events", "Harsh braking"),
                 ("HAC", "Harsh Acceleration Events", "Harsh acceleration"), ("HCO", "Harsh Cornering Events", "Harsh cornering"),
                 ("SBT", "Seatbelt Events", "Seatbelt"), ("COL", "Collision Events", "Possible collision")]

MINUTE_RULES = ["IDL", "AFH", "UNP"]       # metric is minutes -> event duration
SECOND_RULES = ["SBT"]                     # metric is seconds -> event duration

OUTCOMES = {
    "default": (["Coaching conversation", "Formal warning", "No further action - explained", "Training booked"], [.55, .12, .23, .10]),
    "COL": (["Incident report & insurer notified", "Vehicle defect raised", "No further action - explained"], [.55, .25, .20]),
    "ENG": (["Vehicle defect raised - workshop booked", "VOR - vehicle off road"], [.8, .2]),
    "UNP": (["Device refitted / tamper investigation", "Formal warning"], [.75, .25]),
    "AFH": (["Unauthorised use - disciplinary", "Coaching conversation", "No further action - explained"], [.35, .30, .35]),
}

# code, description, system, severity, applies, base rate per active vehicle-day, modifier
DTC = [
    ("P2002", "Diesel particulate filter efficiency below threshold", "Aftertreatment", "Medium", "dLCV", 0.0011, "urban"),
    ("P2463", "Diesel particulate filter soot accumulation", "Aftertreatment", "High", "dLCV", 0.0009, "urban"),
    ("P0401", "Exhaust gas recirculation flow insufficient", "Emissions", "Medium", "dLCV", 0.0008, "urban"),
    ("P0299", "Turbocharger underboost", "Engine", "Medium", "diesel", 0.0006, ""),
    ("P0087", "Fuel rail pressure too low", "Fuel system", "High", "diesel", 0.0004, ""),
    ("P20EE", "SCR NOx catalyst efficiency below threshold", "Aftertreatment", "Medium", "dLCV", 0.0007, "winter"),
    ("P0562", "System voltage low", "Electrical", "Low", "all", 0.0010, "winter"),
    ("U0100", "Lost communication with engine control module", "Network", "Medium", "all", 0.0003, ""),
    ("C0035", "Left front wheel speed sensor circuit", "Brakes / ABS", "High", "all", 0.0003, ""),
    ("P0128", "Coolant thermostat below regulating temperature", "Cooling", "Low", "diesel", 0.0005, "winter"),
    ("P0AA6", "High-voltage battery isolation fault", "HV battery", "Critical", "ev", 0.0006, ""),
    ("P0A7F", "Traction battery pack deterioration", "HV battery", "High", "ev", 0.0003, ""),
    ("P1E00", "On-board charger fault", "Charging", "Medium", "ev", 0.0007, "winter"),
    ("SPN 3251 FMI 0", "DPF differential pressure high", "Aftertreatment", "High", "hgv", 0.0012, ""),
    ("SPN 4364 FMI 18", "SCR conversion efficiency low", "Aftertreatment", "Medium", "hgv", 0.0014, "winter"),
    ("SPN 3226 FMI 2", "Aftertreatment outlet NOx sensor erratic", "Aftertreatment", "Medium", "hgv", 0.0010, ""),
    ("SPN 1761 FMI 1", "AdBlue (DEF) tank level very low", "Aftertreatment", "Medium", "hgv", 0.0015, ""),
    ("SPN 100 FMI 1", "Engine oil pressure very low", "Engine", "Critical", "diesel", 0.00008, ""),
    ("SPN 110 FMI 0", "Engine coolant temperature high", "Cooling", "Critical", "hgv", 0.00012, "summer"),
    ("SPN 1569 FMI 31", "Engine protection torque derate", "Engine", "High", "hgv", 0.0003, ""),
    ("SPN 1067 FMI 2", "ABS modulator valve fault", "Brakes / ABS", "High", "hgv", 0.0003, ""),
    ("SPN 168 FMI 1", "Battery potential (voltage) low", "Electrical", "Low", "hgv", 0.0008, "winter"),
]


# =========================================================================== generator hooks (E = the engine module)
def peak_days(dates):
    """Parcel peak: Black Friday to Christmas."""
    return ((dates.month == 11) & (dates.day >= 15)) | ((dates.month == 12) & (dates.day <= 23))


def relocate_vehicles(E):
    """24/7 hubs carry most of the artics / 18t rigids."""
    hgv_big = np.isin(E.cls.vehicle_class.values[E.v_cls], ["44t artic tractor", "18t rigid"])
    hub_ids = np.where(E.dep.pattern.values == "24/7")[0]
    move = hgv_big & (E.rng.random(E.NV) < 0.55)
    E.v_dep[move] = E.rng.choice(hub_ids, move.sum())


def vehicle_attributes(E):
    rng, veh, NV = E.rng, E.veh, E.NV
    veh["model_year"] = rng.choice([2019, 2020, 2021, 2022, 2023, 2024, 2025], NV, p=[.06, .10, .17, .22, .22, .16, .07])
    veh.loc[veh.powertrain == "Electric", "model_year"] = rng.choice([2022, 2023, 2024, 2025], (veh.powertrain == "Electric").sum())
    veh["has_tail_lift"] = (veh.class_group == "HGV") & (veh.vehicle_class != "44t artic tractor") & (rng.random(NV) < 0.7)
    veh["has_tail_lift"] |= (veh.vehicle_class == "Large van (3.5t)") & (rng.random(NV) < 0.12)
    veh["refrigerated"] = (veh.vehicle_class.isin(["7.5t rigid", "18t rigid"])) & (rng.random(NV) < 0.18)


def activity_prob(E):
    """Probability a vehicle works on a given day: 24/7 hubs run HGVs at weekends; peak lifts every day."""
    dow, is_peak, is_bh = E.dow, E.is_peak, E.is_bh
    pattern247 = E.dep.pattern.values[E.v_dep] == "24/7"
    isHGV = E.veh.class_group.values == "HGV"
    p_wd = np.where(pattern247 & isHGV, 0.93, 0.86)
    p_sat = np.where(pattern247 & isHGV, 0.62, 0.42)
    p_sun = np.where(pattern247 & isHGV, 0.34, 0.05)
    prob = np.where(dow[None, :] < 5, p_wd[:, None], np.where(dow[None, :] == 5, p_sat[:, None], p_sun[:, None]))
    prob = np.where(is_peak[None, :], np.minimum(prob + np.where(dow[None, :] < 6, 0.07, 0.10), 0.98), prob)
    return np.where(is_bh[None, :], 0.08, prob)


def after_hours(E):
    rng, NA, vi = E.rng, E.NA, E.vi
    pattern247 = E.dep.pattern.values[E.v_dep] == "24/7"
    isHGV = E.veh.class_group.values == "HGV"
    after_hours_min = np.where(pattern247[vi] & isHGV[vi], rng.gamma(2, 70, NA) * (rng.random(NA) < 0.55), 0)
    private_trips = np.where((E.cl.class_group.values == "LCV") & (rng.random(NA) < 0.035), rng.integers(1, 3, NA), 0)
    return after_hours_min, private_trips


def extra_trip_columns(E):
    return {}


def emit_candidates(E):
    rng, NA, emit, area, at_gate, at_hot, has_hot, gamma = E.rng, E.NA, E.emit, E.area, E.at_gate, E.at_hot, E.has_hot, E.gamma
    A_grp, A_cls, A_risk, A_rain, A_agency, tm, vi, ti = E.A_grp, E.A_cls, E.A_risk, E.A_rain, E.A_agency, E.tm, E.vi, E.ti
    genuine_r = lambda n: 0.9 + gamma(2.0, 0.36, n)          # noqa: E731
    LCV = A_grp == "LCV"
    HGV = ~LCV
    EV = A_cls == "Electric van"
    # --- speeding
    emit("SPD", 0.052 * A_risk * np.where(HGV, 0.45, 1.0), lambda n: 0.9 + gamma(2.0, 0.55, n), True, "Genuine breach", lambda i: area(i, 0.6))
    mm = has_hot("Mis-mapped speed segment")
    emit("SPD", 0.075 * mm * np.where(HGV, 0.7, 1.0), lambda n: 2.0 + gamma(2.0, 1.2, n), False, "Mis-mapped speed limit", at_hot("Mis-mapped speed segment"), 0.93)
    emit("SPD", 0.050 * np.ones(NA), lambda n: 0.5 + gamma(1.5, 0.22, n), False, "GPS drift / brief overshoot", lambda i: area(i, 0.4))
    # --- harsh braking (HGV v1 threshold == v2 threshold)
    emit("HBR", 0.034 * A_risk * np.where(HGV, 0.8, 1.0) * np.where(A_rain > 5, 1.2, 1.0), genuine_r, True, "Genuine breach", lambda i: area(i, 0.4))
    emit("HBR", 0.040 * np.where(HGV, 0.5, 1.0), lambda n: 0.75 + gamma(2.0, 0.11, n), False, "Speed humps at depot gate", at_gate, 0.92)
    jn = has_hot("Junction")
    emit("HBR", 0.036 * jn, lambda n: 0.62 + gamma(2.0, 0.12, n), False, "Junction stop-start", at_hot("Junction"))
    # --- harsh acceleration
    emit("HAC", 0.016 * A_risk, genuine_r, True, "Genuine breach", lambda i: area(i, 0.2))
    emit("HAC", 0.30 * EV, lambda n: 0.86 + gamma(2.0, 0.12, n), False, "Electric van instant torque", lambda i: area(i), 0.90)
    emit("HAC", 0.018 * np.ones(NA), lambda n: 0.72 + gamma(2.0, 0.10, n), False, "Loaded hill start / merge", lambda i: area(i, 0.5))
    # --- harsh cornering
    emit("HCO", 0.019 * A_risk * np.where(HGV, 1.1, 1.0), genuine_r, True, "Genuine breach", lambda i: area(i, 0.3))
    rb = has_hot("Roundabout")
    emit("HCO", 0.050 * rb, lambda n: 0.72 + gamma(2.0, 0.10, n), False, "Roundabout geometry", at_hot("Roundabout"))
    # --- seatbelt
    emit("SBT", 0.013 * A_risk * np.where(A_agency, 1.6, 1.0) * np.where(HGV, 0.7, 1.2), lambda n: 0.9 + gamma(2.0, 0.8, n), True, "Genuine breach", lambda i: area(i, 0.3))
    emit("SBT", 0.085 * LCV, lambda n: 0.17 + gamma(1.3, 0.22, n), False, "Multi-drop yard / low-speed move", lambda i: np.where(rng.random(len(i)) < 0.35, at_gate(i), area(i)), 0.95)
    # --- possible collision
    emit("COL", 0.0009 * A_risk, lambda n: 0.95 + gamma(2.0, 0.30, n), True, "Genuine breach", lambda i: area(i, 0.4))
    emit("COL", 0.0035 * np.ones(NA), lambda n: 0.72 + gamma(2.0, 0.13, n), False, "Pothole / kerb strike", lambda i: area(i), 0.55)
    emit("COL", 0.0030 * np.isin(A_cls, ["7.5t rigid", "18t rigid", "Large van (3.5t)"]), lambda n: 0.72 + gamma(2.0, 0.12, n), False,
         "Tail-lift / load drop", lambda i: np.where(rng.random(len(i)) < 0.5, at_gate(i), area(i)), 0.85)
    # --- idling
    coldf = np.clip((3 - tm) / 4, 0, 2) * (tm < 3)
    emit("IDL", 0.036 * A_risk, lambda n: 0.9 + gamma(2.0, 0.6, n), True, "Genuine breach", lambda i: area(i, 0.2))
    emit("IDL", 0.15 * coldf * (1 + 0.5 * LCV), lambda n: 0.6 + gamma(2.0, 0.30, n), False, "Cold-start de-icing (< 3 C)",
         lambda i: np.where(rng.random(len(i)) < 0.6, at_gate(i), area(i)), 0.95)
    tl = E.veh.has_tail_lift.values[vi] | E.veh.refrigerated.values[vi]
    emit("IDL", 0.13 * tl, lambda n: 0.6 + gamma(2.0, 0.35, n), False, "Tail-lift / PTO in use", lambda i: area(i), 0.95)
    emit("IDL", 0.045 * np.ones(NA), lambda n: 0.6 + gamma(1.5, 0.22, n), False, "Customer loading wait", lambda i: area(i))
    # --- after-hours use
    emit("AFH", 0.0045 * A_risk * LCV, lambda n: 0.6 + gamma(1.5, 1.6, n), True, "Genuine breach", lambda i: area(i))
    p247 = (E.dep.pattern.values[E.v_dep] == "24/7")[vi]
    emit("AFH", 0.11 * p247 * np.where(HGV, 1.6, 0.6) + 0.025 * E.is_peak[ti], lambda n: 0.07 + gamma(1.4, 2.5, n), False,
         "Authorised night shift / early start", lambda i: np.where(rng.random(len(i)) < 0.5, at_gate(i), area(i, 0.7)), 0.95)
    # --- device unplugged
    emit("UNP", 0.0005 * np.ones(NA), lambda n: 1.0 + gamma(2.0, 2.0, n), True, "Genuine breach", lambda i: area(i))
    emit("UNP", 0.007 * np.ones(NA), lambda n: 0.1 + gamma(1.5, 2.0, n), False, "Planned workshop visit", at_gate, 0.95)
    hf = np.zeros(NA, dtype=bool)
    for h, fx in E.harness_fix_i.items():
        hf |= (vi == h) & (ti < fx)
    emit("UNP", 1.3 * hf, lambda n: 0.1 + gamma(1.5, 0.9, n), False, "Loose OBD harness (repeat device)", lambda i: area(i))
    emit("UNP", 0.004 * np.ones(NA), lambda n: 0.1 + gamma(1.5, 0.5, n), False, "Battery isolation / jump start", lambda i: area(i))


def dtc_masks(E):
    LCV = E.A_grp == "LCV"
    EV = E.A_cls == "Electric van"
    diesel = ~EV
    return {"dLCV": LCV & diesel, "diesel": diesel, "all": np.ones(E.NA, bool), "ev": EV, "hgv": ~LCV}


def dtc_adjust(E, code, lam):
    if code == "P2463":
        lam = lam * np.where(E.veh.make_model.values[E.vi] == "Renault Master", 2.4, 1.0)
    return lam


def adjust_t1(E, cd, t1):
    hgv_c = E.A_grp[cd.a.values] == "HGV"
    t1[(cd.rule_id.values == "HBR") & hgv_c] = 1.0              # rigid/artic threshold unchanged at 0.30 g
    return t1


def alert_hours(E, al):
    """Time of day: delivery hours, nights for night-shift sources, outside window for genuine after-hours."""
    rng, n = E.rng, len(al)
    pattern247 = E.dep.pattern.values[E.v_dep] == "24/7"
    isHGV = E.veh.class_group.values == "HGV"
    hour = np.clip(rng.normal(12.5, 3.0, n), 5.5, 20.5)
    night = al.noise_source.values == "Authorised night shift / early start"
    hour[night] = np.where(rng.random(night.sum()) < 0.7, rng.uniform(19.5, 23.99, night.sum()), rng.uniform(0, 5.9, night.sum()))
    afh_g = (al.rule_id.values == "AFH") & al.is_genuine.values
    hour[afh_g] = np.where(rng.random(afh_g.sum()) < 0.6, rng.uniform(19.5, 23.5, afh_g.sum()), rng.uniform(0.5, 5.5, afh_g.sum()))
    cold_i = al.noise_source.values == "Cold-start de-icing (< 3 C)"
    hour[cold_i] = rng.uniform(5.0, 8.5, cold_i.sum())
    p247_al = pattern247[al.vi.values] & isHGV[al.vi.values]
    hour[p247_al & ~night & ~cold_i] = rng.uniform(0, 23.99, (p247_al & ~night & ~cold_i).sum())
    return hour


def v2_thresholds(E, al, v2_thr):
    v2_thr[(al.rule_id.values == "HBR") & (E.A_grp[al.a.values] == "HGV")] = 0.30
    v2_thr[(al.rule_id.values == "HAC") & (E.A_cls[al.a.values] == "Electric van")] = 0.40
    return v2_thr


def severity(E, al, sev):
    sev[(al.rule_id.values == "SPD") & (al.metric_value.values >= 15)] = "High"
    sev[(al.rule_id.values == "ENG") & al.critical.values] = "High"
    return sev


def privacy(E, al, hour):
    rng, n = E.rng, len(al)
    return ((al.rule_id.values == "AFH") & al.is_genuine.values & (rng.random(n) < 0.55)) | \
           ((al.rule_id.values == "IDL") & (hour > 19.5) & (rng.random(n) < 0.5))


def maint_items(E, i):
    veh = E.veh
    items = [("Service", 365, 0.035), ("MOT", 365, 0.006)]
    if veh.class_group[i] == "HGV":
        items += [("PMI (6-weekly safety inspection)", 42, 0.025), ("Tachograph calibration", 730, 0.01)]
    if veh.has_tail_lift[i]:
        items += [("LOLER tail-lift inspection", 182, 0.03)]
    return items


def extra_raw(E, wr):
    """Additional source extracts written by this profile (none for Option B)."""
    return None


# =========================================================================== EDA hook (X = eda_validate module)
def findings_extra(X, F):
    """Findings tied to this fleet's named noise sources and vehicle mix."""
    pre, post, ex, veh, tr, cm = X.pre, X.post, X.ex, X.veh, X.tr, X.cm
    fault = X.fault
    # harness devices
    unp_post = post[post.rule_id == "UNP"]
    F["unp_post_alerts"] = len(unp_post)
    F["unp_post_harness_share"] = float((unp_post.noise_source == "Loose OBD harness (repeat device)").sum() / max(unp_post.is_reviewed.sum(), 1))
    top_unp = ex[ex.rule_id == "UNP"].vehicle_id.value_counts()
    F["unp_top7_share"] = float(top_unp.head(7).sum() / top_unp.sum())
    # eVan torque
    hac_pre = pre[pre.rule_id == "HAC"].merge(veh[["vehicle_id", "powertrain"]], on="vehicle_id")
    F["hac_pre_ev_share_of_fp"] = float((hac_pre[hac_pre.is_false_positive == 1].powertrain == "Electric").mean())
    # cold idling
    idl_pre = pre[pre.rule_id == "IDL"]
    F["idl_pre_cold_fp_share"] = float((idl_pre.noise_source == "Cold-start de-icing (< 3 C)").sum() / idl_pre.is_false_positive.sum())
    # mis-mapped segments
    F["mismapped_fp_pre"] = int((pre.noise_source == "Mis-mapped speed limit").sum())
    F["spd_fp_pre"] = F["fp_by_rule"]["SPD"]["pre"]

    F["completeness_h1_2025"] = float(cm[(cm.index >= "2025-01-01") & (cm.index < "2025-07-01")].mean())
    F["completeness_post_fw"] = float(cm[cm.index >= "2026-08-01"].mean())

    vy_urban = tr[tr.depot_id.isin(["HAY", "BHM", "MAN"])].merge(veh[["vehicle_id", "class_group", "powertrain"]], on="vehicle_id").query("class_group == 'LCV' and powertrain == 'Diesel'").shape[0]
    vy_other = tr[~tr.depot_id.isin(["HAY", "BHM", "MAN"])].merge(veh[["vehicle_id", "class_group", "powertrain"]], on="vehicle_id").query("class_group == 'LCV' and powertrain == 'Diesel'").shape[0]
    dpf = fault[fault.dtc_code.isin(["P2002", "P2463"])]
    F["dpf_urban_ratio"] = float((dpf.depot_id.isin(["HAY", "BHM", "MAN"]).sum() / vy_urban) / ((~dpf.depot_id.isin(["HAY", "BHM", "MAN"])).sum() / vy_other))
    F["aftertreatment_share"] = float((fault.system == "Aftertreatment").mean())


# key order of reports/findings.json (kept stable so a rebuild is byte-identical)
FINDINGS_ORDER = ['pre', 'pilot', 'post', 'alert_volume_change', 'fp_change_pp', 'genuine_retained', 'hours_saved_month', 'fte_released', 'peak_backlog', 'peak_backlog_date', 'backlog_end', 'backlog_post_avg', 'post_sla_weekday', 'post_sla_weekend', 'post_high_sla_weekend', 'pre_low_p90_days', 'top_noise_pre', 'top3_noise_share_pre', 'top_noise_post', 'fp_by_rule', 'pilot_fp_pilot_depots', 'pilot_fp_other_depots', 'unp_post_alerts', 'unp_post_harness_share', 'unp_top7_share', 'hac_pre_ev_share_of_fp', 'idl_pre_cold_fp_share', 'mismapped_fp_pre', 'spd_fp_pre', 'whatif_80', 'whatif_100', 'whatif_120', 'fleet_safety_score', 'fleet_raw_score', 'drivers_scored', 'high_risk_validated', 'high_risk_raw', 'misflagged', 'score_by_employment', 'score_by_tenure', 'miles', 'co2_t', 'idle_cost', 'idle_share', 'utilisation', 'fleet_latest', 'idle_cost_winter_share', 'diesel_mpg', 'gps_completeness', 'gap_per_100h_by_fw', 'completeness_by_fw', 'completeness_first_month', 'completeness_last_month', 'completeness_h1_2025', 'completeness_post_fw', 'gap_by_depot_top', 'unassigned_share', 'private_mode_alerts', 'dpf_urban_ratio', 'dtc_events', 'hc_dtc_per_100vy', 'top_dtc', 'aftertreatment_share', 'overdue_items', 'inspection_items', 'overdue_by_depot', 'due_14', 'pmi_overdue']
