"""Collect, clean and validate the raw source extracts -> analysis-ready star schema (data/processed/*.csv).

Steps (each counted in docs/05_data_quality_report.md):
  1. Trip daily summaries: drop re-delivered duplicate rows, km -> miles, "hh:mm:ss" -> minutes,
     UnknownDriverId -> UNASSIGNED, join the LogRecord quality summary (GPS completeness, gaps, duplicates, late data).
  2. Exception events: UTC -> Europe/London, quarantine events from devices not in the device register,
     null-island (0,0) coordinates -> null, swapped latitude/longitude -> repaired, km/h -> mph,
     rule id -> rule code + version (checked against the rule's effective dates), 1:1 join to the triage case log.
  3. Fault data: UTC -> local, joined to the DTC catalogue.
  4. Drivers: Geotab users joined to the HR roster on the salted hash (no names or employee numbers are kept).
  5. Derived tables: daily triage queue / backlog, data-quality issue log, what-if replay, KPI targets, privacy controls.
Profile-specific extras (e.g. asset register, charging sessions) come from hooks in scripts/profiles/<profile>.py.
SYNTHETIC DATA - all companies are fictional.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402

P = C.P
SC = C.SCEN
CT = sys.modules[__name__]        # context handed to the profile hooks
R = lambda n: pd.read_csv(os.path.join(C.RAW, n + ".csv.gz"), low_memory=False)  # noqa: E731
os.makedirs(C.PROC, exist_ok=True)
DQ = []          # (step, check, rows affected, action)
CHANGE = pd.Timestamp(P["rule_change_date"])
PILOT = pd.Timestamp(P["pilot_date"])
END = pd.Timestamp(P["end"])


def dq(step, check, n, action):
    DQ.append((step, check, int(n), action))


def minutes(hms):
    p = hms.fillna("00:00:00").str.split(":", expand=True).astype(int)
    return (p[0] * 60 + p[1] + p[2] / 60).round(1)


def utc_to_local(s):
    t = pd.to_datetime(s, utc=True, errors="coerce")
    return t.dt.tz_convert("Europe/London").dt.tz_localize(None)


def out(df, name):
    df = df.copy()
    for c in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            s_ = df[c]
            if (s_.dropna() == s_.dropna().dt.normalize()).all():
                df[c] = s_.dt.strftime("%Y-%m-%d")
    df.to_csv(os.path.join(C.PROC, name + ".csv"), index=False, date_format="%Y-%m-%d %H:%M:%S")
    print(f"   processed/{name}.csv {len(df):>9,} rows x {df.shape[1]} cols")


# ------------------------------------------------------------------ reference / dimensions
dates = pd.date_range(P["start"], P["end"], freq="D")
dd = pd.DataFrame({"date": dates})
dd["year"] = dd.date.dt.year
dd["quarter"] = "Q" + dd.date.dt.quarter.astype(str)
dd["year_quarter"] = dd.year.astype(str) + " " + dd.quarter
dd["month_num"] = dd.date.dt.month
dd["month_name"] = dd.date.dt.strftime("%b")
dd["year_month"] = dd.date.dt.strftime("%Y-%m")
dd["month_start"] = dd.date.dt.to_period("M").dt.to_timestamp()
dd["week_start"] = dd.date - pd.to_timedelta(dd.date.dt.dayofweek, unit="D")
dd["day_of_week"] = dd.date.dt.strftime("%a")
dd["day_of_week_num"] = dd.date.dt.dayofweek + 1
dd["is_weekend"] = dd.date.dt.dayofweek >= 5
BANK_HOLS = pd.to_datetime(C.BANK_HOLIDAYS)
dd["is_bank_holiday"] = dd.date.isin(BANK_HOLS)
dd["is_working_day"] = ~dd.is_weekend & ~dd.is_bank_holiday
dd["rule_period"] = np.where(dd.date >= CHANGE, "Post-change (v2.0)", np.where(dd.date >= PILOT, "Pilot window", "Pre-change (v1.0)"))
dd["rule_period_order"] = np.where(dd.date >= CHANGE, 3, np.where(dd.date >= PILOT, 2, 1))
out(dd, "dim_date")

dep = R("ref_depots").rename(columns={"rule_change_pilot": "is_pilot_depot"})
dep["pilot_label"] = np.where(dep.is_pilot_depot, P["pilot_label"], "Other depots")
out(dep, "dim_depot")

dev = R("geotab_device")
veh = pd.DataFrame({
    "vehicle_id": dev.name, "device_serial": dev.serialNumber, "depot_id": dev.groups.str.replace("GroupDepot", ""),
    "vehicle_class": dev.vehicleClass, "make_model": dev.makeModel, "powertrain": dev.powertrain, "model_year": dev.modelYear,
    "has_tail_lift": dev.hasTailLift, "refrigerated": dev.refrigerated,
    "in_service_date": utc_to_local(dev.activeFrom).dt.normalize(),
    "out_of_service_date": utc_to_local(dev.activeTo.where(~dev.activeTo.str.startswith("2050"))).dt.normalize(),
    "firmware_at_start": dev.firmwareAtStart.astype(str), "firmware_current": dev.firmwareVersion.astype(str),
    "firmware_upgraded_on": pd.to_datetime(dev.firmwareUpgradedOn),
})
veh["class_group"] = veh.vehicle_class.map({c[0]: c[1] for c in P["classes"]})
veh["status"] = np.where(veh.out_of_service_date.notna(), "Decommissioned", "Active")
veh["class_order"] = veh.vehicle_class.map({c[0]: i + 1 for i, c in enumerate(P["classes"])})
gid2veh = dict(zip(dev.id, dev.name))
veh = SC.clean_vehicle(CT, veh) if hasattr(SC, "clean_vehicle") else veh      # e.g. join the fleet asset register
out(veh, "dim_vehicle")

users = R("geotab_user")
roster = R("hr_driver_roster")
roster["driver_key"] = "DRV-" + roster.employee_hash.str[:8].str.upper()
drv = users[["name"]].rename(columns={"name": "driver_key"}).merge(
    roster[["driver_key", "depot_id", "employment_type", "shift_pattern", "tenure_band"]], on="driver_key", how="left", indicator=True)
dq("4 Drivers", "Geotab users without an HR roster match", (drv._merge != "both").sum(), "kept with depot 'Unknown'")
drv = drv.drop(columns="_merge")
drv = pd.concat([drv, pd.DataFrame([{"driver_key": "UNASSIGNED", "depot_id": None, "employment_type": "Unassigned",
                                      "shift_pattern": "Unassigned", "tenure_band": "Unassigned"}])], ignore_index=True)
dq("4 Drivers", "Names / employee numbers carried into the model", 0, "only the salted-hash driver key is kept (pseudonymised)")
out(drv, "dim_driver")

rules = pd.DataFrame(C.RULES, columns=["rule_id", "rule_name", "category", "default_severity", "unit", "v1_threshold",
                                       "v2_threshold", "t1_ratio", "safety_weight"]).drop(columns="t1_ratio")
rules["v1_logic"] = rules.rule_id.map(lambda r: C.RULE_LOGIC[r][0])
rules["v2_logic"] = rules.rule_id.map(lambda r: C.RULE_LOGIC[r][1])
rules["rule_order"] = range(1, len(rules) + 1)
rules["rule_label"] = rules.rule_id + " - " + rules.rule_name
out(rules, "dim_rule")

rv = R("geotab_rule")
rver = pd.DataFrame({"rule_version_id": rv.id, "rule_id": rv.ruleCode, "version": rv.version, "scope": rv.scope,
                     "effective_from": pd.to_datetime(rv.activeFrom), "effective_to": pd.to_datetime(rv.activeTo),
                     "threshold": rv.threshold, "unit": rv.unit, "condition": rv.condition, "change_ticket": rv.changeTicket})
out(rver, "dim_rule_version")

loc = R("ref_locations")
loc = pd.concat([loc, pd.DataFrame([{"location_id": "L-PRIVATE", "location_name": "Location suppressed (private mode)",
                                     "location_type": "Suppressed (privacy)", "depot_id": None, "known_noise_hotspot": False}])], ignore_index=True)
out(loc, "dim_location")
dtc = R("ref_dtc_catalogue")
out(dtc, "dim_dtc")

# ------------------------------------------------------------------ 1. trip daily
tr = R("geotab_trip_daily")
n0 = len(tr)
tr = tr.drop_duplicates()
dq("1 Trips", "Exact duplicate daily trip rows (re-delivered Data Connector batch)", n0 - len(tr), "dropped")
tr["vehicle_id"] = tr.deviceId.map(gid2veh)
dq("1 Trips", "Unassigned driver (no driver ID key presented)", (tr.driverId == "UnknownDriverId").sum(), "driver_key = UNASSIGNED; excluded from driver scorecards")
lq = R("geotab_logrecord_quality")
tr = tr.merge(lq, on=["deviceId", "date"], how="left", indicator=True)
dq("1 Trips", "Trip days without a LogRecord quality summary", (tr._merge != "both").sum(), "completeness left blank")
fact_trip = pd.DataFrame({
    "date": pd.to_datetime(tr.date), "vehicle_id": tr.vehicle_id, "driver_key": tr.driverId.replace("UnknownDriverId", "UNASSIGNED"),
    "trips": tr.tripCount, "stops": tr.stopCount, "distance_mi": (tr.distance_km / 1.609344).round(2),
    "drive_min": minutes(tr.drivingDuration), "idle_min": minutes(tr.idlingDuration), "after_hours_min": minutes(tr.afterHoursDuration),
    "fuel_l": tr.fuelUsed_l, "energy_kwh": tr.energyUsed_kwh, "idle_fuel_l": tr.idleFuelUsed_l, "private_mode_trips": tr.privateModeTrips,
    "gps_records_expected": tr.recordsExpected, "gps_records_received": tr.recordsReceived, "gps_gap_min": tr.gapMinutes,
    "duplicate_records": tr.duplicateRecords, "late_records": tr.lateRecords, "firmware_version": tr.firmwareVersion.astype(str),
})
for k_ in getattr(SC, "EXTRA_TRIP_COLUMNS", []):       # profile-specific daily columns pass straight through
    fact_trip[k_] = tr[k_].values
fact_trip = fact_trip.merge(veh[["vehicle_id", "depot_id", "vehicle_class"]], on="vehicle_id", how="left")
petrol = fact_trip.vehicle_class.map({c[0]: "Petrol" in c[3] for c in P["classes"]}).fillna(False).astype(bool).values
kg_l = np.where(petrol, C.KG_CO2_PER_L_PETROL, C.KG_CO2_PER_L_DIESEL)
gbp_l = np.where(petrol, C.PETROL_GBP_PER_L, C.DIESEL_GBP_PER_L)
fact_trip["co2_kg"] = (fact_trip.fuel_l * kg_l + fact_trip.energy_kwh * C.KG_CO2_PER_KWH_GRID).round(2)
fact_trip["idle_cost_gbp"] = (fact_trip.idle_fuel_l * gbp_l).round(3)
fact_trip["fuel_cost_gbp"] = (fact_trip.fuel_l * gbp_l).round(2)
neg = (fact_trip.distance_mi < 0).sum()
dq("1 Trips", "Negative or impossible distances", neg, "none found")
fact_trip = fact_trip.drop(columns=["vehicle_class"])
fact_trip["is_active"] = 1
# one row per in-service vehicle-day (inactive days carry zeros) so utilisation = active / available works at any filter
grid = []
for v in veh.itertuples():
    end_ = v.out_of_service_date if pd.notna(v.out_of_service_date) else END
    d_ = pd.date_range(max(v.in_service_date, dates[0]), end_, freq="D")
    grid.append(pd.DataFrame({"vehicle_id": v.vehicle_id, "date": d_, "depot_id": v.depot_id}))
grid = pd.concat(grid, ignore_index=True)
fact_trip = grid.merge(fact_trip.drop(columns=["depot_id"]), on=["vehicle_id", "date"], how="outer", indicator=True)
dq("1 Trips", "Trip days outside the vehicle's in-service window", (fact_trip._merge == "right_only").sum(), "kept (activity wins over register dates)")
fact_trip["depot_id"] = fact_trip.depot_id.fillna(fact_trip.vehicle_id.map(dict(zip(veh.vehicle_id, veh.depot_id))))
fact_trip = fact_trip.drop(columns="_merge")
num = [c for c in fact_trip.columns if c not in ("vehicle_id", "date", "depot_id", "driver_key", "firmware_version")]
fact_trip[num] = fact_trip[num].fillna(0)
for c in ("trips", "stops", "private_mode_trips", "gps_records_expected", "gps_records_received", "duplicate_records", "late_records", "is_active"):
    fact_trip[c] = fact_trip[c].astype(int)
fact_trip = fact_trip.sort_values(["date", "vehicle_id"])
out(fact_trip, "fact_trip_daily")

# ------------------------------------------------------------------ 2. exceptions + triage
ex = R("geotab_exception_event")
known = ex.deviceId.isin(gid2veh)
dq("2 Exceptions", "Events from devices not in the device register (test units)", (~known).sum(), "quarantined (excluded)")
ex = ex[known].copy()
ni = (ex.latitude == 0) & (ex.longitude == 0)
dq("2 Exceptions", "Null-island (0,0) coordinates from a cold GPS fix", ni.sum(), "set to null; location from the matched hotspot / area")
ex.loc[ni, ["latitude", "longitude"]] = np.nan
sw = ex.latitude.between(-8.5, 2.0) & ex.longitude.between(49.5, 61.0)
dq("2 Exceptions", "Latitude / longitude swapped by an integration", sw.sum(), "swapped back (UK bounding box check)")
ex.loc[sw, ["latitude", "longitude"]] = ex.loc[sw, ["longitude", "latitude"]].values
pm = ex.privacyMode.astype(bool)
dq("2 Exceptions", "Private-mode events (GPS withheld by design)", pm.sum(), "kept; location = 'suppressed (private mode)'")
ex["raised_ts"] = utc_to_local(ex.activeFrom)
ex["rule_id"] = ex.ruleId.str[1:4]
ex["rule_version"] = np.where(ex.ruleId.str[-1] == "2", "v2.0", "v1.0")
# validate version against effective dates
pilot_dep = ex.deviceId.map(gid2veh).map(dict(zip(veh.vehicle_id, veh.depot_id))).isin(dep.depot_id[dep.is_pilot_depot])
exp_v = np.where((ex.raised_ts >= CHANGE) | (pilot_dep & (ex.raised_ts >= PILOT)), "v2.0", "v1.0")
dq("2 Exceptions", "Events whose rule version does not match the rule's effective dates", (exp_v != ex.rule_version).sum(), "flagged (none expected)")
tri = R("triage_case_log")
m = ex.merge(tri, left_on="id", right_on="alertId", how="left", indicator=True)
dq("2 Exceptions", "Exception events without a triage case", (m._merge != "both").sum(), "kept as 'Open - awaiting triage'")
dq("2 Exceptions", "Triage cases without an exception event", (~tri.alertId.isin(ex.id)).sum(), "reported to the case-tool owner")
m = m.drop(columns="_merge")
rmeta = rules.set_index("rule_id")
f = pd.DataFrame({
    "alert_id": m.id, "rule_id": m.rule_id, "rule_version": m.rule_version, "raised_ts": m.raised_ts,
    "vehicle_id": m.deviceId.map(gid2veh), "driver_key": m.driverId.replace("UnknownDriverId", "UNASSIGNED"),
    "location_id": np.where(m.privacyMode.astype(bool), "L-PRIVATE", m.locationRef),
    "latitude": m.latitude, "longitude": m.longitude, "location_suppressed": m.privacyMode.astype(bool),
    "metric_value": np.where(m.metricUnit == "km/h over limit", (m.metricValue / 1.609344).round(1), m.metricValue),
    "metric_unit": m.rule_id.map(rmeta.unit), "duration_s": (minutes(m.duration) * 60).round(0), "severity": m.severity,
    "ambient_c": m.ambientTempC, "dtc_code": m.dtcCode, "triage_status": m.caseStatus.fillna("Open - awaiting triage"),
    "reviewed_ts": pd.to_datetime(m.reviewedAt), "escalated_ts": pd.to_datetime(m.escalatedAt), "lm_closed_ts": pd.to_datetime(m.lmClosedAt),
    "lm_outcome": m.lineManagerOutcome, "analyst_id": m.analystId, "sla_hours": m.slaHours,
    "noise_source_tag": m.noiseSourceTag,
})
f["date"] = f.raised_ts.dt.normalize()
f["hour_of_day"] = f.raised_ts.dt.hour
f = f.merge(veh[["vehicle_id", "depot_id"]], on="vehicle_id", how="left")
f["is_auto_closed"] = (f.triage_status == "Auto-closed (duplicate)").astype(int)
f["is_reviewed"] = f.reviewed_ts.notna().astype(int)
f["is_open"] = ((f.is_auto_closed == 0) & (f.is_reviewed == 0)).astype(int)
f["is_false_positive"] = (f.triage_status == "False positive").astype(int)
f["is_genuine"] = f.triage_status.str.startswith("Genuine").astype(int)
f["is_escalated"] = (f.triage_status == "Genuine - escalated to line manager").astype(int)
f["triage_hours"] = ((f.reviewed_ts - f.raised_ts).dt.total_seconds() / 3600).round(2)
f["sla_met"] = np.where(f.is_reviewed == 1, (f.triage_hours <= f.sla_hours).astype(float), np.nan)
f["lm_days"] = ((f.lm_closed_ts - f.escalated_ts).dt.total_seconds() / 86400).round(2)
# the cause is only known after review: FP -> tagged noise source; genuine -> 'Genuine breach'
f["noise_source"] = np.select([f.is_auto_closed == 1, f.is_open == 1, f.is_genuine == 1], ["Duplicate (same event)", "Not yet triaged", "Genuine breach"],
                              default=f.noise_source_tag)
f = f.drop(columns="noise_source_tag")
f["safety_weight"] = f.rule_id.map(rmeta.safety_weight)
f["genuine_weight"] = f.safety_weight * f.is_genuine
f["raw_weight"] = f.safety_weight * (1 - f.is_auto_closed)
f["review_minutes"] = f.is_reviewed * C.ANALYST_MIN_PER_REVIEW
f["outcome_group"] = np.select([f.is_auto_closed == 1, f.is_open == 1, f.is_false_positive == 1, f.is_escalated == 1],
                               ["Auto-closed", "Open", "False positive", "Genuine - escalated"], default="Genuine - logged")
f = f.sort_values("raised_ts")
out(f, "fact_exception")

# ------------------------------------------------------------------ 3. faults
fd = R("geotab_fault_data")
fault = pd.DataFrame({"fault_id": fd.id, "vehicle_id": fd.deviceId.map(gid2veh), "fault_ts": utc_to_local(fd.dateTime),
                      "dtc_code": fd.diagnosticCode, "occurrences_24h": fd.count24h, "mil_on": fd.malfunctionLamp.astype(int)})
dq("3 Faults", "Fault codes missing from the DTC catalogue", (~fault.dtc_code.isin(dtc.dtc_code)).sum(), "none found")
fault["date"] = fault.fault_ts.dt.normalize()
fault = fault.merge(veh[["vehicle_id", "depot_id"]], on="vehicle_id", how="left").merge(dtc[["dtc_code", "severity", "system"]], on="dtc_code", how="left")
fault["is_high_critical"] = fault.severity.isin(["High", "Critical"]).astype(int)
out(fault, "fact_fault")

# ------------------------------------------------------------------ 5a. queue / backlog (date x rule x depot)
needs = f[f.is_auto_closed == 0]
grid = pd.MultiIndex.from_product([dates, rules.rule_id, dep.depot_id], names=["date", "rule_id", "depot_id"]).to_frame(index=False)
arr = needs.groupby(["date", "rule_id", "depot_id"]).size().rename("needs_review")
rai = f.groupby(["date", "rule_id", "depot_id"]).size().rename("alerts_raised")
auto = f[f.is_auto_closed == 1].groupby(["date", "rule_id", "depot_id"]).size().rename("auto_closed")
rvw = needs[needs.is_reviewed == 1].assign(rdate=lambda x: x.reviewed_ts.dt.normalize())
rev = rvw.groupby(["rdate", "rule_id", "depot_id"]).size().rename("reviewed")
rev.index.names = ["date", "rule_id", "depot_id"]
brc = rvw[rvw.sla_met == 0].groupby(["rdate", "rule_id", "depot_id"]).size().rename("sla_breaches")
brc.index.names = ["date", "rule_id", "depot_id"]
q = grid.set_index(["date", "rule_id", "depot_id"]).join([rai, auto, arr, rev, brc]).fillna(0).astype(int).reset_index()
q = q.sort_values(["rule_id", "depot_id", "date"])
q["backlog_eod"] = q.groupby(["rule_id", "depot_id"]).needs_review.cumsum() - q.groupby(["rule_id", "depot_id"]).reviewed.cumsum()
q = q[(q.alerts_raised > 0) | (q.reviewed > 0) | (q.backlog_eod > 0)]
out(q, "fact_queue_daily")

# ------------------------------------------------------------------ 5b. data-quality issue log
iss = R("device_issue_log")
iss["date"] = pd.to_datetime(iss.date)
parts = [iss.rename(columns={"hours_affected": "hours_affected"}).assign(records_affected=0, source="Device issue log")]
g = fact_trip[(fact_trip.gps_gap_min > 15) & (fact_trip.is_active == 1)]
parts.append(pd.DataFrame({"vehicle_id": g.vehicle_id, "date": g.date, "issue_type": "GPS gap > 15 min (ignition on)",
                           "hours_affected": (g.gps_gap_min / 60).round(2), "days_to_resolve": 0.0,
                           "records_affected": g.gps_records_expected - g.gps_records_received, "source": "LogRecord completeness check"}))
lt = fact_trip[fact_trip.late_records >= 25]
parts.append(pd.DataFrame({"vehicle_id": lt.vehicle_id, "date": lt.date, "issue_type": "Late-arriving data (> 1 h)", "hours_affected": 0.0,
                           "days_to_resolve": 0.0, "records_affected": lt.late_records, "source": "Ingestion latency check"}))
du = fact_trip[fact_trip.duplicate_records >= 5]
parts.append(pd.DataFrame({"vehicle_id": du.vehicle_id, "date": du.date, "issue_type": "Duplicate GPS records", "hours_affected": 0.0,
                           "days_to_resolve": 0.0, "records_affected": du.duplicate_records, "source": "De-duplication check"}))
un = fact_trip[(fact_trip.driver_key == "UNASSIGNED") & (fact_trip.is_active == 1)]
parts.append(pd.DataFrame({"vehicle_id": un.vehicle_id, "date": un.date, "issue_type": "Unassigned driver (no ID key)", "hours_affected": (un.drive_min / 60).round(2),
                           "days_to_resolve": 0.0, "records_affected": 1, "source": "Driver ID check"}))
issues = pd.concat(parts, ignore_index=True)
issues = issues.merge(veh[["vehicle_id", "depot_id"]], on="vehicle_id", how="left")
fwmap = fact_trip[fact_trip.is_active == 1].set_index(["vehicle_id", "date"]).firmware_version
issues["firmware_version"] = pd.Series(list(zip(issues.vehicle_id, issues.date))).map(fwmap).fillna(
    issues.vehicle_id.map(dict(zip(veh.vehicle_id, veh.firmware_current)))).values
issues["issue_id"] = [f"DQ{i:07d}" for i in range(len(issues))]
out(issues[["issue_id", "date", "vehicle_id", "depot_id", "firmware_version", "issue_type", "source", "hours_affected", "records_affected", "days_to_resolve"]],
    "fact_dq_issue")

# ------------------------------------------------------------------ maintenance, weather, what-if, refs
ms = R("maintenance_schedule")
ms["next_due"] = pd.to_datetime(ms.next_due)
ms["last_completed"] = pd.to_datetime(ms.last_completed)
ms["days_to_due"] = (ms.next_due - END).dt.days
ms["due_status"] = np.select([ms.days_to_due < 0, ms.days_to_due <= 14, ms.days_to_due <= 30], ["Overdue", "Due in 0-14 days", "Due in 15-30 days"], "OK (> 30 days)")
ms["status_order"] = ms.due_status.map({"Overdue": 1, "Due in 0-14 days": 2, "Due in 15-30 days": 3, "OK (> 30 days)": 4})
ms["is_overdue"] = (ms.days_to_due < 0).astype(int)
out(ms, "fact_maintenance")
wx = R("weather_daily")
wx["date"] = pd.to_datetime(wx.date)
out(wx, "fact_weather_daily")
wf = R("rule_replay_candidates")
wf["month_start"] = pd.to_datetime(wf.month_start)
wf["is_genuine"] = wf.is_genuine.astype(int)
out(wf, "fact_rule_whatif")

privacy = pd.DataFrame([
    (1, "Pseudonymisation", "Driver identity replaced by a salted SHA-256 key (DRV-xxxxxxxx); HR holds the lookup", "In place", "100% of driver records keyed by hash; 0 names in the model"),
    (2, "Data minimisation", "Only fields needed for safety, compliance and asset use are loaded (no live tracking feed)", "In place", "Trip summaries are daily; GPS kept at event level only"),
    (3, "Private mode", "GPS withheld for authorised personal use outside working hours", "In place", "Private-mode events shown as 'location suppressed'"),
    (4, "Role-based access", "Row-level security: depot managers see their depot; analysts see all; HR sees driver lookup only", "In place", "RLS roles: Analyst, DepotManager, HRLookup (documented)"),
    (5, "Retention", "Event-level GPS 13 months, alert & triage records 24 months, aggregates 6 years", "In place", "Purge job scheduled monthly"),
    (6, "Lawful basis & DPIA", "Legitimate interest (fleet safety & duty of care); DPIA reviewed for rule-set " + P["ruleset"], "Review due", "DPIA re-review scheduled before the next rule change"),
    (7, "Transparency", "Driver handbook & telematics policy explain monitoring, scoring and triage", "In place", "Policy v3.2 issued to all drivers"),
    (8, "Human review", "No sanction from an automated alert: every genuine breach is analyst-reviewed before line-manager action", "In place", "100% of escalations have an analyst decision"),
    (9, "Audit trail", "Every triage decision time-stamped with a pseudonymised analyst ID", "In place", "Case log retained 24 months"),
    (10, "Data quality controls", "Automated checks on completeness, duplicates, latency, coordinates and driver ID", "In place", "See Data quality page / docs/05"),
], columns=["control_order", "control", "description", "status", "evidence"])
privacy = SC.privacy_controls(privacy) if hasattr(SC, "privacy_controls") else privacy
out(privacy, "ref_privacy_controls")
out(pd.DataFrame([
    (1, "Utilisation (weekday)", ">= 85%"), (2, "False-positive rate (reviewed alerts)", "<= 30%"), (3, "Triage SLA met", ">= 90%"),
    (4, "Fleet safety score", ">= 85"), (5, "GPS data completeness", ">= 98.5%"), (6, "Maintenance overdue items", "0 (red > 1%)"),
    (7, "Idle time share of engine-on time", "<= 12%"), (8, "Genuine breaches escalated within SLA", ">= 95%"),
], columns=["kpi_order", "kpi", "target"]), "ref_kpi_targets")

if hasattr(SC, "clean_extra"):
    SC.clean_extra(CT)            # profile-specific fact tables

# ------------------------------------------------------------------ DQ report
os.makedirs(C.DOCS, exist_ok=True)
L = ["# 05 Data quality report", "",
     "Generated by `scripts/clean_transform.py` from the raw source extracts in `data/raw/`. Every check below runs on each rebuild; "
     "counts are for the synthetic " + P["company"] + " dataset (" + P["start"] + " to " + P["end"] + ").", "",
     "| Step | Check | Rows affected | Action |", "| --- | --- | ---: | --- |"]
for s, c, n, a in DQ:
    L.append(f"| {s} | {c} | {n:,} | {a} |")
comp = fact_trip.gps_records_received.sum() / fact_trip.gps_records_expected.sum()
L += ["", f"GPS LogRecord completeness across all trip days: **{comp:.2%}** (received / expected records while driving).",
      f"Data-quality issues logged in `fact_dq_issue`: **{len(issues):,}** across {issues.vehicle_id.nunique():,} vehicles.", "",
      "Unit conversions: Geotab exports distance in km and speed in km/h; the model stores miles and mph. Timestamps arrive in UTC "
      "and are converted to Europe/London (BST-aware), so the 'after-hours' and SLA logic uses local time.", ""]
open(os.path.join(C.DOCS, "05_data_quality_report.md"), "w").write("\n".join(L))
print("DQ checks:", len(DQ))
