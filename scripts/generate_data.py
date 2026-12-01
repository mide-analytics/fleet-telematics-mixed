"""Shared engine: generate a synthetic, Geotab-style telematics dataset for the selected fleet profile.

Writes "source system extracts" to data/raw/ (gzipped CSV), in the shapes an analyst actually receives:
  geotab_device, geotab_user, geotab_rule, geotab_trip_daily, geotab_exception_event, geotab_fault_data,
  geotab_logrecord_quality       <- MyGeotab entities (UTC timestamps, km, km/h, "hh:mm:ss" durations)
  triage_case_log                <- alert-triage case tool (analyst decisions, line-manager outcomes)
  hr_driver_roster               <- HR roster keyed on a salted hash (no names leave HR)
  maintenance_schedule           <- workshop system snapshot
  weather_daily                  <- Met Office-style daily minimum temperature / rainfall per depot
  device_issue_log               <- device health issues raised by the telematics team
Injected data-quality issues (duplicates, unassigned drivers, null-island / swapped coordinates, late records,
orphan device ids) are repaired and reported by clean_transform.py.
Fleet-specific behaviour (rules, noise sources, activity patterns, fault codes) comes from the profile module's
hooks in scripts/profiles/<profile>.py, called below as SC.<hook>(E) where E is this module.
Re-parameterise with FLEET_PROFILE (see config.py).  SYNTHETIC DATA - all companies are fictional.
"""
import hashlib
import math
import os
import sys
import time
import heapq

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402

P = C.P
SC = C.SCEN
E = sys.modules[__name__]           # engine context handed to the profile hooks
rng = np.random.default_rng(C.SEED)
T0 = time.time()


def log(msg):
    print(f"[{time.time() - T0:6.1f}s] {msg}", flush=True)


# =========================================================================== calendar & depots
dates = pd.date_range(P["start"], P["end"], freq="D")
ND = len(dates)
dow = dates.dayofweek.values                      # 0 = Mon
doy = dates.dayofyear.values
BANK_HOLS = pd.to_datetime(C.BANK_HOLIDAYS)
is_bh = dates.isin(BANK_HOLS)
is_peak = np.asarray(SC.peak_days(dates))
CHANGE = pd.Timestamp(P["rule_change_date"])
PILOT = pd.Timestamp(P["pilot_date"])

dep = pd.DataFrame(P["depots"], columns=["depot_id", "depot_name", "region", "nation", "lat", "lon", "share", "pattern",
                                          "pilot", "climate_offset", "signal_factor"])
NDEP = len(dep)
dep_idx = {d: i for i, d in enumerate(dep.depot_id)}

# weather: daily minimum temperature (AR(1) anomalies + seasonal cycle + cold snaps) and rainfall
season = 6.2 * np.cos(2 * np.pi * (doy - 200) / 365.25)
tmin = np.zeros((NDEP, ND))
rain = np.zeros((NDEP, ND))
anom = np.zeros(ND)
for t in range(1, ND):
    anom[t] = 0.75 * anom[t - 1] + rng.normal(0, 1.7)
snaps = P["cold_snaps"]
snap = np.zeros(ND)
for s, n, dlt in snaps:
    i0 = dates.get_loc(pd.Timestamp(s))
    snap[i0:i0 + n] += dlt
for i, r in dep.iterrows():
    local = 0.6 * anom + rng.normal(0, 0.9, ND)
    tmin[i] = 6.4 + season + r.climate_offset + local + snap
    wet = rng.random(ND) < (0.48 + 0.08 * np.cos(2 * np.pi * (doy - 15) / 365.25) + (0.08 if r.depot_id in P["wet_depots"] else 0))
    rain[i] = np.where(wet, rng.gamma(1.1, 4.2, ND), 0.0)

# =========================================================================== vehicles & devices
NV = P["n_vehicles"]
cls = pd.DataFrame(P["classes"], columns=["vehicle_class", "class_group", "share", "powertrain", "models", "economy",
                                          "miles_day", "avg_mph", "idle_lph", "stops_day"])
v_cls = rng.choice(len(cls), NV, p=cls.share / cls.share.sum())
v_dep = rng.choice(NDEP, NV, p=dep.share / dep.share.sum())
SC.relocate_vehicles(E)
veh = pd.DataFrame({
    "vehicle_id": [f"{P['vehicle_prefix']}-{i + 1:04d}" for i in range(NV)],
    "class_i": v_cls, "depot_i": v_dep,
})
veh["vehicle_class"] = cls.vehicle_class.values[v_cls]
veh["class_group"] = cls.class_group.values[v_cls]
veh["powertrain"] = cls.powertrain.values[v_cls]
veh["make_model"] = [cls.models[c][rng.integers(0, 3)] for c in v_cls]
veh["depot_id"] = dep.depot_id.values[v_dep]
SC.vehicle_attributes(E)
start_i = np.where(rng.random(NV) < 0.06, rng.integers(30, ND - 60, NV), 0)
end_i = np.where(rng.random(NV) < 0.035, rng.integers(200, ND, NV), ND)
veh["in_service_date"] = dates[start_i]
veh["out_of_service_date"] = [dates[e - 1] if e < ND else pd.NaT for e in end_i]
veh["start_i"], veh["end_i"] = start_i, end_i
# Geotab GO9 devices; ~22% on an older firmware branch with more GPS gaps until the 2026 campaign
old_fw = rng.random(NV) < 0.22
fw_start, fw_end = (dates.get_loc(pd.Timestamp(x)) for x in P["firmware_campaign"])
upgrade_i = np.where(old_fw & (rng.random(NV) < 0.88), rng.integers(fw_start, fw_end, NV), ND)
veh["device_serial"] = [f"G9{hashlib.md5(f'dev{i}'.encode()).hexdigest()[:8].upper()}" for i in range(NV)]
veh["geotab_device_id"] = [f"b{hashlib.md5(f'gid{i}'.encode()).hexdigest()[:8].upper()}" for i in range(NV)]
FW_OLD, FW_NEW = P["firmware"]
veh["firmware_start"] = np.where(old_fw, FW_OLD, FW_NEW)
veh["upgrade_i"] = upgrade_i
veh["firmware_current"] = np.where(old_fw & (upgrade_i >= ND), FW_OLD, FW_NEW)
veh["firmware_upgraded_on"] = [dates[u] if (o and u < ND) else pd.NaT for o, u in zip(old_fw, upgrade_i)]
h_grp, h_n, h_fixed = P["harness"]        # loose OBD harness -> repeat unplug alerts
harness = rng.choice(np.where(veh.class_group == h_grp)[0], h_n, replace=False)
harness_fix_i = {h: (rng.integers(int(ND * 0.55), ND) if k < h_fixed else ND) for k, h in enumerate(harness)}
veh["harness_fault"] = False
veh.loc[harness, "harness_fault"] = True
log(f"vehicles {NV}, depots {NDEP}, days {ND}")

# =========================================================================== drivers (pseudonymised)
SALT = P["hr_salt"]
drv_rows = []
for di, d in dep.iterrows():
    nveh = int((veh.depot_i == di).sum())
    nd = int(round(nveh * P["drivers_per_vehicle"]))
    for k in range(nd):
        emp = f"E{di:02d}{k:04d}"
        h = hashlib.sha256((SALT + emp).encode()).hexdigest()
        agency = rng.random() < P["agency_share"]
        drv_rows.append({
            "driver_key": "DRV-" + h[:8].upper(), "employee_hash": h, "depot_i": di, "depot_id": d.depot_id,
            "employment_type": "Agency" if agency else "Employed",
            "shift_pattern": rng.choice(["Early", "Day", "Late", "Night"], p=P["shift_probs"][d.pattern]),
            "tenure_band": rng.choice(["< 6 months", "6-24 months", "2-5 years", "5+ years"], p=[.14, .26, .32, .28] if not agency else [.45, .35, .15, .05]),
        })
drv = pd.DataFrame(drv_rows)
risk = rng.lognormal(0, 0.42, len(drv))
risk *= np.where(drv.employment_type == "Agency", 1.25, 1.0) * np.where(drv.tenure_band == "< 6 months", 1.2, 1.0)
risk[rng.random(len(drv)) < 0.03] *= 2.6
drv["risk"] = risk
NDRV = len(drv)
log(f"drivers {NDRV}")

# primary driver per vehicle (same depot)
dep_drivers = {di: np.where(drv.depot_i.values == di)[0] for di in range(NDEP)}
primary = np.array([rng.choice(dep_drivers[d]) for d in v_dep])

# =========================================================================== vehicle-day activity (Trip daily summary)
pattern247 = dep.pattern.values[v_dep] == "24/7"
isHGV = veh.class_group.values == "HGV"
prob = SC.activity_prob(E)
dayi = np.arange(ND)[None, :]
inservice = (dayi >= start_i[:, None]) & (dayi < end_i[:, None])
active = (rng.random((NV, ND)) < prob) & inservice
vi, ti = np.nonzero(active)
NA = len(vi)
log(f"active vehicle-days {NA:,}")
cl = cls.iloc[v_cls[vi]].reset_index(drop=True)
season_m = 1 + np.where(is_peak[ti], 0.12, 0) + 0.04 * np.cos(2 * np.pi * (doy[ti] - 350) / 365.25)
miles = cl.miles_day.values * rng.lognormal(0, 0.24, NA) * season_m
drive_min = miles / cl.avg_mph.values * 60 * rng.lognormal(0, 0.08, NA)
tm = tmin[v_dep[vi], ti]
cold = np.clip((3 - tm) / 6, 0, 1.5)
idle_share = cl.class_group.map(lambda g: P["idle_share"].get(g, 0.11)).values.astype(float) * (1 + 0.9 * cold) * rng.lognormal(0, 0.3, NA)
idle_min = drive_min * idle_share
stops = rng.poisson(cl.stops_day.values * season_m)
trips = stops + 1
swap = rng.random(NA) < cl.vehicle_class.map(lambda c: P.get("swap_rate", {}).get(c, 0.15)).values.astype(float)   # another driver that day
drv_i = primary[vi].copy()
for di in range(NDEP):
    m = swap & (v_dep[vi] == di)
    drv_i[m] = rng.choice(dep_drivers[di], m.sum())
econ = cl.economy.values
electric = cl.powertrain.values == "Electric"
idle_l = idle_min / 60 * cl.idle_lph.values
winter_eff = 1 + 0.18 * cold
fuel_l = np.where(electric, 0, miles / econ * C.L_PER_UK_GALLON * winter_eff + idle_l)
kwh = np.where(electric, miles / econ * winter_eff, 0)
after_hours_min, private_trips = SC.after_hours(E)
# data quality per vehicle-day
fw_old_now = old_fw[vi] & (ti < upgrade_i[vi])
sig = dep.signal_factor.values[v_dep[vi]]
expected = np.round(drive_min * 2).astype(int)            # ~1 GPS LogRecord per 30 s while driving
gap_rate = 0.010 * np.where(fw_old_now, 3.4, 1.0) * sig
gap_min = np.minimum(rng.exponential(1, NA) * drive_min * gap_rate * (rng.random(NA) < 0.45) * 2.2, drive_min * 0.6)
received = np.maximum(expected - np.round(gap_min * 2).astype(int), 0)
dups = rng.poisson(np.where(fw_old_now, 3.2, 0.9))
late = rng.poisson(0.006 * expected * sig * np.where(fw_old_now, 1.6, 1.0))
unassigned = rng.random(NA) < cl.class_group.map(lambda g: P["unassigned_rate"].get(g, 0.022)).values.astype(float)
trip = pd.DataFrame({
    "vi": vi, "ti": ti, "di": drv_i, "vehicle_id": veh.vehicle_id.values[vi], "date": dates[ti],
    "depot_id": dep.depot_id.values[v_dep[vi]], "driver_key": np.where(unassigned, "UNASSIGNED", drv.driver_key.values[drv_i]),
    "trips": trips, "stops": stops, "distance_mi": miles.round(2), "drive_min": drive_min.round(1), "idle_min": idle_min.round(1),
    "fuel_l": fuel_l.round(2), "energy_kwh": kwh.round(2), "idle_fuel_l": idle_l.round(3), "after_hours_min": after_hours_min.round(1),
    "private_mode_trips": private_trips, "gps_records_expected": expected, "gps_records_received": received,
    "gps_gap_min": gap_min.round(1), "duplicate_records": dups, "late_records": late, "tmin_c": tm.round(1),
})
EXTRA_TRIP = SC.extra_trip_columns(E)       # profile-specific daily columns (e.g. private mileage, charging)
for k_, v_ in EXTRA_TRIP.items():
    trip[k_] = v_
log("trip daily built")

# =========================================================================== candidate detections -> exception events
RULES = {r[0]: r for r in C.RULES}
hot = pd.DataFrame(P["hotspots"], columns=["depot_id", "name", "kind", "lat", "lon"])

# location dimension: depot gates, hotspots, depot area cells, motorway corridors
loc_rows = []
for i, d in dep.iterrows():
    loc_rows.append((f"L-{d.depot_id}-GATE", f"{d.depot_name} - {P['gate_label']}", "Depot gate / yard", d.lat, d.lon, d.depot_id, True,
                     P["gate_reason"]))
for k, h in hot.iterrows():
    loc_rows.append((f"L-{h.depot_id}-H{k:02d}", h["name"], h.kind, h.lat, h.lon, h.depot_id, True,
                     P["hotspot_reasons"][h.kind]))
BEARINGS = [("N", 0), ("NE", 45), ("E", 90), ("SE", 135), ("S", 180), ("SW", 225), ("W", 270), ("NW", 315)]
for i, d in dep.iterrows():
    short = d.depot_name.split(" (")[0].split(" ")[0]
    for rad in (5, 14):
        for bn, bdeg in BEARINGS:
            la = d.lat + rad * math.cos(math.radians(bdeg)) / 69.0
            lo = d.lon + rad * math.sin(math.radians(bdeg)) / (69.0 * math.cos(math.radians(d.lat)))
            loc_rows.append((f"L-{d.depot_id}-{bn}{rad}", f"{short} {P['area_label']} {bn} ({rad} mi)", P["area_type"], la, lo, d.depot_id, False, None))
CORRIDORS = P["corridors"]
for k, (nm, la, lo, d) in enumerate(CORRIDORS):
    loc_rows.append((f"L-MWY-{k:02d}", nm, "Motorway corridor", la, lo, d, False, None))
loc = pd.DataFrame(loc_rows, columns=["location_id", "location_name", "location_type", "latitude", "longitude", "depot_id", "known_noise_hotspot", "noise_reason"])
area_locs = {d: loc.index[(loc.depot_id == d) & (loc.location_type == P["area_type"])].values for d in dep.depot_id}
mwy_locs = {d: loc.index[(loc.depot_id == d) & (loc.location_type == "Motorway corridor")].values for d in dep.depot_id}
gate_loc = {d: loc.index[loc.location_id == f"L-{d}-GATE"][0] for d in dep.depot_id}
hot_locs = {(d, kind): loc.index[(loc.depot_id == d) & (loc.location_type == kind)].values
            for d in dep.depot_id for kind in P["hotspot_reasons"]}

A_dep = v_dep[vi]
A_cls = cl.vehicle_class.values
A_grp = cl.class_group.values
A_risk = drv.risk.values[drv_i]
A_agency = drv.employment_type.values[drv_i] == "Agency"
A_rain = rain[A_dep, ti]
A_sat = dow[ti] == 5
dep_ids = dep.depot_id.values


def gamma(k, s, n):
    return rng.gamma(k, s, n)


cand = []   # list of dict(rule, idx (active row), r, genuine, source, loc)


def emit(rule, lam, rdist, genuine, source, loc_fn, exempt_p=0.0, v1_blind=False):
    """Poisson candidates per active vehicle-day. r = metric / v2 threshold; exempt_v2 = suppressed by v2 logic;
    v1_blind = the v1 rule could not see this breach at all (e.g. no vehicle-class speed limits / no tachograph feed)."""
    n = rng.poisson(np.clip(lam, 0, None))
    idx = np.repeat(np.arange(NA), n)
    if len(idx) == 0:
        return
    r = rdist(len(idx))
    df_ = pd.DataFrame({"rule_id": rule, "a": idx, "r": r, "is_genuine": genuine, "noise_source": source,
                        "loc_i": loc_fn(idx), "exempt_v2": rng.random(len(idx)) < exempt_p})
    if v1_blind:
        df_["v1_blind"] = True
    cand.append(df_)


def area(idx, mwy_share=0.0):
    out = np.empty(len(idx), dtype=int)
    dd = A_dep[idx]
    hg = np.isin(A_grp[idx], P["mwy_groups"]) & (rng.random(len(idx)) < mwy_share)
    for di, d in enumerate(dep_ids):
        m = (dd == di) & ~hg
        out[m] = rng.choice(area_locs[d], m.sum())
        m2 = (dd == di) & hg
        out[m2] = rng.choice(mwy_locs[d] if len(mwy_locs[d]) else area_locs[d], m2.sum())
    return out


def at_gate(idx):
    return np.array([gate_loc[d] for d in dep_ids[A_dep[idx]]], dtype=int)


def at_hot(kind):
    def f(idx):
        out = np.empty(len(idx), dtype=int)
        for di, d in enumerate(dep_ids):
            m = A_dep[idx] == di
            if m.any():
                choices = hot_locs[(d, kind)]
                out[m] = rng.choice(choices, m.sum()) if len(choices) else gate_loc[d]
        return out
    return f


def has_hot(kind):
    return np.array([len(hot_locs[(d, kind)]) > 0 for d in dep_ids])[A_dep]


SC.emit_candidates(E)          # profile: genuine breaches + every noise source, per rule

# --- engine faults (FaultData) -> ENG candidates
DTC = SC.DTC
urban = np.isin(dep_ids[A_dep], P["urban_depots"])
winter = np.isin(dates.month.values[ti], [11, 12, 1, 2, 3])
summer = np.isin(dates.month.values[ti], [6, 7, 8])
MASKS = SC.dtc_masks(E)
fault_parts = []
for code, desc, system, sev, applies, base, mod in DTC:
    mask = MASKS[applies]
    lam = base * mask * (2.6 if mod == "urban" else 1.0) ** (urban if mod == "urban" else 0)
    if mod == "winter":
        lam = lam * np.where(winter, 1.9, 0.7)
    if mod == "summer":
        lam = lam * np.where(summer, 2.0, 0.8)
    lam = SC.dtc_adjust(E, code, lam)
    n = rng.poisson(lam)
    idx = np.repeat(np.arange(NA), n)
    if len(idx):
        occ = 1 + rng.poisson({"Low": 0.3, "Medium": 0.7, "High": 1.4, "Critical": 2.0}[sev], len(idx))
        fault_parts.append(pd.DataFrame({"a": idx, "dtc_code": code, "occurrences_24h": occ,
                                         "mil_on": rng.random(len(idx)) < {"Low": .35, "Medium": .75, "High": .95, "Critical": 1.0}[sev]}))
dtc = pd.DataFrame(DTC, columns=["dtc_code", "description", "system", "severity", "applies_to", "base_rate", "modifier"])
faults = pd.concat(fault_parts, ignore_index=True)
faults = faults.merge(dtc[["dtc_code", "severity"]], on="dtc_code")
fm = faults[faults.mil_on]
eng = pd.DataFrame({"rule_id": "ENG", "a": fm.a.values, "r": np.minimum(fm.occurrences_24h.values / 2.0, 3.5),
                    "is_genuine": fm.severity.isin(["High", "Critical"]).values,
                    "noise_source": np.where(fm.severity.isin(["High", "Critical"]), "Genuine breach", "Transient / non-critical fault"),
                    "loc_i": area(fm.a.values, 0.4), "exempt_v2": False, "dtc_code": fm.dtc_code.values,
                    "critical": fm.severity.isin(["High", "Critical"]).values})
cand.append(eng)
cd = pd.concat(cand, ignore_index=True)
cd["dtc_code"] = cd.get("dtc_code")
cd["critical"] = cd["critical"].fillna(False).astype(bool)
cd["v1_blind"] = cd["v1_blind"].fillna(False).astype(bool) if "v1_blind" in cd else False   # v1 could not see it (missing data feed)
cd["vi"], cd["ti"] = vi[cd.a.values], ti[cd.a.values]
log(f"candidate detections {len(cd):,}")

# ---------------------------------------------------------------- rule versions & firing
t1 = cd.rule_id.map({k: v[7] for k, v in RULES.items()}).values.copy()
t1 = SC.adjust_t1(E, cd, t1)
cdate = dates[cd.ti.values]
pilot_dep = dep.pilot.values[A_dep[cd.a.values]]
v2_live = (cdate >= CHANGE) | (pilot_dep & (cdate >= PILOT))
fires_v1 = (cd.r.values >= t1) & ~cd.v1_blind.values
fires_v2 = ((cd.r.values >= 1.0) | cd.critical.values) & ~cd.exempt_v2.values
cd["rule_version"] = np.where(v2_live, "v2.0", "v1.0")
cd["fired"] = np.where(v2_live, fires_v2, fires_v1)
cd["fires_v1"], cd["fires_v2"] = fires_v1, fires_v2
# what-if replay pool: every candidate the live (v2) logic does not exempt, at >= 50% of the v2 threshold
pool = cd[(cd.r >= 0.5) & ~cd.exempt_v2].copy()
pool["ratio_bucket"] = np.minimum(np.floor(pool.r.values / 0.05 + 1e-9) * 0.05, 3.0).round(2)
pool["month_start"] = dates[pool.ti.values].to_period("M").to_timestamp()
whatif = (pool.groupby(["rule_id", "month_start", "ratio_bucket", "is_genuine", "noise_source"], as_index=False)
          .size().rename(columns={"size": "candidates"}))

al = cd[cd.fired].copy().reset_index(drop=True)
n = len(al)
hour = SC.alert_hours(E, al)
al["raised_ts"] = dates[al.ti.values] + pd.to_timedelta(hour * 3600, unit="s").round("s")
v2_thr = al.rule_id.map({k: v[6] for k, v in RULES.items()}).values.copy()
v2_thr = SC.v2_thresholds(E, al, v2_thr)
al["metric_value"] = (al.r.values * v2_thr).round(2)
al.loc[al.rule_id == "ENG", "metric_value"] = (al.loc[al.rule_id == "ENG", "r"] * 2).round()
al["threshold_value"] = np.where(al.rule_version == "v2.0", v2_thr,
                                 al.rule_id.map({k: v[5] for k, v in RULES.items()}).values)
al["duration_s"] = np.where(al.rule_id.isin(SC.MINUTE_RULES), al.metric_value * 60,
                            np.where(al.rule_id.isin(SC.SECOND_RULES), al.metric_value, rng.uniform(0.6, 25, n))).round(0)
sev = al.rule_id.map({k: v[3] for k, v in RULES.items()}).values.copy()
sev = SC.severity(E, al, sev)
al["severity"] = sev
al["vehicle_id"] = veh.vehicle_id.values[al.vi.values]
al["depot_id"] = dep_ids[A_dep[al.a.values]]
al["driver_key"] = trip.driver_key.values[al.a.values]
al["location_id"] = loc.location_id.values[al.loc_i.values]
lat = loc.latitude.values[al.loc_i.values] + rng.normal(0, 0.006, n)
lon = loc.longitude.values[al.loc_i.values] + rng.normal(0, 0.009, n)
privacy = SC.privacy(E, al, hour)
al["privacy_mode"] = privacy
al["latitude"] = np.where(privacy, np.nan, lat.round(5))
al["longitude"] = np.where(privacy, np.nan, lon.round(5))
al["ambient_c"] = tmin[A_dep[al.a.values], al.ti.values].round(1)
al["is_duplicate"] = False
# duplicates: v1 re-raises the same event (no de-duplication window); v2 adds a 5-minute de-dup window at source
dup_p = np.where(al.rule_version == "v2.0", P["dup_p"][1], P["dup_p"][0])
dmask = rng.random(n) < dup_p
dupl = al[dmask].copy()
dupl["raised_ts"] = dupl.raised_ts + pd.to_timedelta(rng.integers(20, 240, len(dupl)), unit="s")
dupl["is_duplicate"] = True
al = pd.concat([al, dupl], ignore_index=True).sort_values("raised_ts").reset_index(drop=True)
al["alert_id"] = [f"EX{i + 1:07d}" for i in range(len(al))]
log(f"exception events {len(al):,} (duplicates {al.is_duplicate.sum():,})")

# =========================================================================== triage queue simulation
SLA = P["sla_hours"]
prio = al.severity.map({"High": 0, "Medium": 1, "Low": 2}).values
review_needed = ~al.is_duplicate.values
raised = al.raised_ts.values.astype("datetime64[s]").astype(np.int64)
order = np.argsort(raised, kind="stable")
cap = P["analyst_capacity_per_day"]
reviewed_ts = np.full(len(al), -1, dtype=np.int64)
heap = []
ptr = 0
idxs = [i for i in order if review_needed[i]]
day0 = int(np.datetime64(P["start"], "s").astype(np.int64))
for d in range(ND + 30):
    dt = pd.Timestamp(P["start"]) + pd.Timedelta(days=d)
    if dt.dayofweek >= 5 or dt in set(BANK_HOLS):
        continue
    cap_d = int(cap * (0.82 if dt.month in (8, 12) else 1.0) * rng.uniform(0.92, 1.05))   # summer / Christmas leave
    start = day0 + d * 86400 + 8 * 3600
    step = (9.5 * 3600) / cap_d
    for k in range(cap_d):
        t = start + int(k * step)
        while ptr < len(idxs) and raised[idxs[ptr]] <= t:
            i = idxs[ptr]
            heapq.heappush(heap, (prio[i], raised[i], i))
            ptr += 1
        if not heap:
            if ptr >= len(idxs):
                break
            continue
        _, _, i = heapq.heappop(heap)
        reviewed_ts[i] = t + int(rng.integers(30, 600))
al["reviewed_ts"] = pd.to_datetime(np.where(reviewed_ts > 0, reviewed_ts, np.iinfo(np.int64).min), unit="s", errors="coerce")
al.loc[reviewed_ts <= 0, "reviewed_ts"] = pd.NaT
al.loc[al.is_duplicate, "reviewed_ts"] = pd.NaT
end_ts = pd.Timestamp(P["end"]) + pd.Timedelta(hours=23, minutes=59)
al.loc[al.reviewed_ts > end_ts, "reviewed_ts"] = pd.NaT       # still open at the data cut-off
# outcomes
st = np.where(al.is_duplicate, "Auto-closed (duplicate)",
              np.where(al.reviewed_ts.isna(), "Open - awaiting triage",
                       np.where(al.is_genuine, "Genuine", "False positive")))
esc_p = al.severity.map({"High": 1.0, "Medium": 0.85, "Low": 0.55}).values
escal = (st == "Genuine") & (rng.random(len(al)) < esc_p)
st = np.where(escal, "Genuine - escalated to line manager", np.where(st == "Genuine", "Genuine - logged (no escalation)", st))
al["triage_status"] = st
al["escalated_ts"] = pd.NaT
al.loc[escal, "escalated_ts"] = al.loc[escal, "reviewed_ts"] + pd.to_timedelta(rng.integers(5, 45, escal.sum()), unit="m")
OUT = SC.OUTCOMES
lm = np.array([None] * len(al), dtype=object)
for r_ in al.rule_id.unique():
    m = escal & (al.rule_id.values == r_)
    opts, pw = OUT.get(r_, OUT["default"])
    lm[m] = rng.choice(opts, m.sum(), p=pw)
al["lm_outcome"] = lm
lm_days = rng.gamma(2.0, 1.6, len(al))
al["lm_closed_ts"] = pd.NaT
al.loc[escal, "lm_closed_ts"] = al.loc[escal, "escalated_ts"] + pd.to_timedelta(lm_days[escal] * 86400, unit="s").round("s")
al.loc[al.lm_closed_ts > end_ts, ["lm_closed_ts"]] = pd.NaT
al.loc[escal & al.lm_closed_ts.isna(), "lm_outcome"] = "Awaiting line-manager review"
al["analyst_id"] = np.where(al.reviewed_ts.notna(), [f"AN-{k:02d}" for k in rng.integers(1, 7, len(al))], None)
al["sla_hours"] = al.severity.map(SLA)
log("triage simulated")

# =========================================================================== device issue log & maintenance
issues = []
for i in range(NV):
    lam = 2.2 * (2.8 if old_fw[i] else 1.0) * (ND / 365)
    k = rng.poisson(lam)
    for _ in range(k):
        t = int(rng.integers(max(start_i[i], 0), max(end_i[i], start_i[i] + 1)))
        if old_fw[i] and t >= upgrade_i[i] and rng.random() < 0.65:
            continue
        issues.append((veh.vehicle_id[i], dates[t], "Device not communicating > 24 h", round(float(rng.gamma(1.6, 30)), 1)))
unp_events = cd[(cd.rule_id == "UNP")]
for a_, r_ in zip(unp_events.a.values, unp_events.r.values):
    issues.append((veh.vehicle_id.values[vi[a_]], dates[ti[a_]], "Device power loss (unplugged)", round(float(r_ * 10 / 60), 2)))
odo = rng.choice(NA, 900, replace=False)
for a_ in odo:
    issues.append((veh.vehicle_id.values[vi[a_]], dates[ti[a_]], "Odometer jump > 500 mi", 0.0))
dev_issues = pd.DataFrame(issues, columns=["vehicle_id", "date", "issue_type", "hours_affected"])
dev_issues["days_to_resolve"] = np.round(rng.gamma(1.8, 2.2, len(dev_issues)) * np.where(dev_issues.issue_type.str.startswith("Device not"), 1.6, 0.6), 1)

asof = pd.Timestamp(P["end"])
mrows = []
for i in range(NV):
    if end_i[i] < ND:
        continue
    vg, vc, d = veh.class_group[i], veh.vehicle_class[i], veh.depot_id[i]
    poor = 2.6 if d in P["poor_maint_depots"] else 1.0
    items = SC.maint_items(E, i)
    for item, interval, p_over in items:
        if rng.random() < p_over * poor:
            due = asof - pd.Timedelta(days=int(rng.integers(1, 21)))
        else:
            due = asof + pd.Timedelta(days=int(rng.integers(0, interval)))
        mrows.append((veh.vehicle_id[i], d, item, due - pd.Timedelta(days=interval), due))
maint = pd.DataFrame(mrows, columns=["vehicle_id", "depot_id", "inspection_type", "last_completed", "next_due"])
log("issues & maintenance built")

# =========================================================================== write raw source extracts (Geotab units / UTC)
os.makedirs(C.RAW, exist_ok=True)


def wr(df, name):
    df.to_csv(os.path.join(C.RAW, name + ".csv.gz"), index=False, compression="gzip")
    print(f"   raw/{name}.csv.gz  {len(df):>9,} rows")


def hms(minutes):
    s = np.round(np.asarray(minutes, dtype=float) * 60).astype(np.int64)
    return [f"{x // 3600:02d}:{(x % 3600) // 60:02d}:{x % 60:02d}" for x in s]


def to_utc(ts):
    s = pd.to_datetime(ts)
    loc_ = s.dt.tz_localize("Europe/London", ambiguous=False, nonexistent="shift_forward")
    return loc_.dt.tz_convert("UTC").dt.strftime("%Y-%m-%dT%H:%M:%S.000Z").where(s.notna(), None)


gid = dict(zip(veh.vehicle_id, veh.geotab_device_id))
wr(pd.DataFrame({
    "id": veh.geotab_device_id, "name": veh.vehicle_id, "serialNumber": veh.device_serial, "deviceType": "GO9",
    "vehicleIdentificationNumber": [f"WVX{hashlib.md5(v.encode()).hexdigest()[:14].upper()}" for v in veh.vehicle_id],
    "groups": "GroupDepot" + veh.depot_id, "vehicleClass": veh.vehicle_class, "makeModel": veh.make_model, "powertrain": veh.powertrain,
    "modelYear": veh.model_year, "hasTailLift": veh.has_tail_lift, "refrigerated": veh.refrigerated,
    "activeFrom": to_utc(veh.in_service_date), "activeTo": to_utc(veh.out_of_service_date).fillna("2050-01-01T00:00:00.000Z"),
    "firmwareVersion": veh.firmware_current, "firmwareAtStart": veh.firmware_start,
    "firmwareUpgradedOn": veh.firmware_upgraded_on.dt.strftime("%Y-%m-%d"),
}), "geotab_device")
wr(pd.DataFrame({"id": "b" + drv.employee_hash.str[:6], "name": drv.driver_key, "isDriver": True,
                 "driverGroups": "GroupDepot" + drv.depot_id, "keyId": "KEY-" + drv.employee_hash.str[8:14].str.upper()}), "geotab_user")
wr(pd.DataFrame({"employee_hash": drv.employee_hash, "depot_id": drv.depot_id, "employment_type": drv.employment_type,
                 "shift_pattern": drv.shift_pattern, "tenure_band": drv.tenure_band}), "hr_driver_roster")
rv = []
for rid, name, cat, sv, unit, th1, th2, *_ in C.RULES:
    rv.append((f"a{rid}1", rid, name, cat, sv, "v1.0", "Fleet", P["start"], (CHANGE - pd.Timedelta(days=1)).strftime("%Y-%m-%d"), th1, unit, C.RULE_LOGIC[rid][0], "BASELINE"))
    rv.append((f"a{rid}2", rid, name, cat, sv, "v2.0", P["pilot_scope"], P["pilot_date"], (CHANGE - pd.Timedelta(days=1)).strftime("%Y-%m-%d"), th2, unit, C.RULE_LOGIC[rid][1], P["change_tickets"][0]))
    rv.append((f"a{rid}3", rid, name, cat, sv, "v2.0", "Fleet", P["rule_change_date"], "", th2, unit, C.RULE_LOGIC[rid][1], P["change_tickets"][1]))
wr(pd.DataFrame(rv, columns=["id", "ruleCode", "name", "category", "defaultSeverity", "version", "scope", "activeFrom", "activeTo",
                             "threshold", "unit", "condition", "changeTicket"]), "geotab_rule")

dfmt = trip.date.dt.strftime("%Y-%m-%d")
traw = pd.DataFrame({
    "deviceId": trip.vehicle_id.map(gid), "driverId": trip.driver_key.replace("UNASSIGNED", "UnknownDriverId"), "date": dfmt,
    "tripCount": trip.trips, "stopCount": trip.stops, "distance_km": (trip.distance_mi * 1.609344).round(3),
    "drivingDuration": hms(trip.drive_min), "idlingDuration": hms(trip.idle_min), "afterHoursDuration": hms(trip.after_hours_min),
    "fuelUsed_l": trip.fuel_l, "energyUsed_kwh": trip.energy_kwh, "idleFuelUsed_l": trip.idle_fuel_l,
    "privateModeTrips": trip.private_mode_trips,
})
for k_ in EXTRA_TRIP:
    traw[k_] = trip[k_].values
# inject: 0.4% exact duplicate rows (re-delivered Data Connector batches)
dup_rows = traw.sample(frac=0.004, random_state=1)
traw = pd.concat([traw, dup_rows], ignore_index=True)
wr(traw, "geotab_trip_daily")
wr(pd.DataFrame({"deviceId": trip.vehicle_id.map(gid), "date": dfmt, "recordsExpected": trip.gps_records_expected,
                 "recordsReceived": trip.gps_records_received, "gapMinutes": trip.gps_gap_min, "duplicateRecords": trip.duplicate_records,
                 "lateRecords": trip.late_records, "firmwareVersion": np.where(old_fw[trip.vi.values] & (trip.ti.values < upgrade_i[trip.vi.values]), FW_OLD, FW_NEW)}),
   "geotab_logrecord_quality")
rid2gid = {r[0]: f"a{r[0]}" for r in C.RULES}
lat_raw = al.latitude.values.copy()
lon_raw = al.longitude.values.copy()
k1 = rng.random(len(al)) < 0.0025     # null island (0,0) from a cold GPS fix
k2 = (rng.random(len(al)) < 0.0015) & ~k1   # latitude/longitude swapped by an integration
lat_raw[k1], lon_raw[k1] = 0.0, 0.0
lat_raw[k2], lon_raw[k2] = al.longitude.values[k2], al.latitude.values[k2]
eraw = pd.DataFrame({
    "id": al.alert_id, "ruleId": al.rule_id.map(rid2gid) + np.where(al.rule_version == "v2.0", "2", "1"),
    "deviceId": al.vehicle_id.map(gid), "driverId": al.driver_key.replace("UNASSIGNED", "UnknownDriverId"),
    "activeFrom": to_utc(al.raised_ts), "duration": hms(al.duration_s / 60), "latitude": lat_raw, "longitude": lon_raw,
    "metricValue": np.where(al.rule_id == "SPD", (al.metric_value * 1.609344).round(2), al.metric_value),
    "metricUnit": np.where(al.rule_id == "SPD", "km/h over limit", al.rule_id.map({k: v[4] for k, v in RULES.items()})),
    "locationRef": al.location_id, "privacyMode": al.privacy_mode, "ambientTempC": al.ambient_c, "dtcCode": al.dtc_code,
})
# inject: 120 events on devices not in the device list (decommissioned test units), to be quarantined
orph = eraw.sample(120, random_state=2).copy()
orph["deviceId"] = [f"bTEST{k:02d}" for k in rng.integers(0, 9, 120)]
orph["id"] = [f"EXT{k:06d}" for k in range(120)]
eraw = pd.concat([eraw, orph], ignore_index=True)
wr(eraw, "geotab_exception_event")
wr(pd.DataFrame({
    "alertId": al.alert_id, "caseStatus": al.triage_status, "severity": al.severity, "slaHours": al.sla_hours,
    "raisedAt": al.raised_ts.dt.strftime("%Y-%m-%d %H:%M:%S"), "reviewedAt": al.reviewed_ts.dt.strftime("%Y-%m-%d %H:%M:%S"),
    "escalatedAt": al.escalated_ts.dt.strftime("%Y-%m-%d %H:%M:%S"), "lmClosedAt": al.lm_closed_ts.dt.strftime("%Y-%m-%d %H:%M:%S"),
    "lineManagerOutcome": al.lm_outcome, "analystId": al.analyst_id, "noiseSourceTag": al.noise_source,
}), "triage_case_log")
fl = faults.copy()
fl["ts"] = dates[ti[fl.a.values]] + pd.to_timedelta(rng.uniform(6, 20, len(fl)) * 3600, unit="s").round("s")
wr(pd.DataFrame({"id": [f"FD{i:07d}" for i in range(len(fl))], "deviceId": veh.geotab_device_id.values[vi[fl.a.values]],
                 "dateTime": to_utc(fl.ts), "diagnosticCode": fl.dtc_code, "count24h": fl.occurrences_24h,
                 "malfunctionLamp": fl.mil_on}), "geotab_fault_data")
wr(dtc.drop(columns=["base_rate", "modifier"]), "ref_dtc_catalogue")
wr(loc, "ref_locations")
wr(pd.DataFrame({"depot_id": dep.depot_id, "depot_name": dep.depot_name, "region": dep.region, "nation": dep.nation,
                 "latitude": dep.lat, "longitude": dep.lon, "operating_pattern": dep.pattern, "rule_change_pilot": dep.pilot}), "ref_depots")
wx = pd.DataFrame({"depot_id": np.repeat(dep.depot_id.values, ND), "date": np.tile(dfmt.unique() if False else dates.strftime("%Y-%m-%d"), NDEP),
                   "tmin_c": tmin.ravel().round(1), "rain_mm": rain.ravel().round(1)})
wr(wx, "weather_daily")
wr(maint.assign(last_completed=maint.last_completed.dt.strftime("%Y-%m-%d"), next_due=maint.next_due.dt.strftime("%Y-%m-%d")), "maintenance_schedule")
wr(dev_issues.assign(date=dev_issues.date.dt.strftime("%Y-%m-%d")), "device_issue_log")
wr(whatif.assign(month_start=whatif.month_start.dt.strftime("%Y-%m-%d")), "rule_replay_candidates")
SC.extra_raw(E, wr)                # profile-specific source extracts (e.g. asset register, charge sessions)

# console summary for calibration
pre = al[(al.raised_ts < PILOT) & ~al.is_duplicate]
post = al[(al.rule_version == "v2.0") & ~al.is_duplicate & (al.raised_ts >= CHANGE)]
ad_pre = active[:, :dates.get_loc(PILOT)].sum()
ad_post = active[:, dates.get_loc(CHANGE):].sum()
print("\nrule  v1/veh-day  v1 FP%   v2/veh-day  v2 FP%  genuine kept")
for rid in [r[0] for r in C.RULES]:
    a1 = pre[pre.rule_id == rid]
    a2 = post[post.rule_id == rid]
    g1 = a1.is_genuine.sum() / max(ad_pre, 1)
    g2 = a2.is_genuine.sum() / max(ad_post, 1)
    print(f"{rid}   {len(a1) / ad_pre:9.4f}  {1 - a1.is_genuine.mean():6.1%}  {len(a2) / ad_post:9.4f}  {1 - a2.is_genuine.mean():6.1%}  {g2 / max(g1, 1e-9):6.1%}")
print(f"ALL   {len(pre) / ad_pre:9.4f}  {1 - pre.is_genuine.mean():6.1%}  {len(post) / ad_post:9.4f}  {1 - post.is_genuine.mean():6.1%}")
for nm, a_ in (("pre", pre), ("post", post)):
    rv_ = a_[a_.reviewed_ts.notna()]
    tt = (rv_.reviewed_ts - rv_.raised_ts).dt.total_seconds() / 3600
    print(f"{nm}: reviewed {len(rv_):,}  SLA met {(tt <= rv_.sla_hours).mean():.1%}  median h {tt.median():.1f}  p90 h {tt.quantile(.9):.1f}")
op = al[al.reviewed_ts.isna() & ~al.is_duplicate]
print("open at cut-off:", len(op))
log("done")
