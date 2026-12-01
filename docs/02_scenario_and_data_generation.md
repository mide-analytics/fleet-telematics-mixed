# 02 Scenario & data generation

All data is produced by `scripts/generate_data.py` (seed `20241101`, about 45 s). The engine is shared with the logistics project. Everything specific to this fleet (depots, classes, rules, noise sources, register fields and hooks) is in `scripts/profiles/mixed.py`, selected by the folder name `...-mixed` or `FLEET_PROFILE=mixed`.

## Fleet (profile `mixed`, Option C)

* **1,860 vehicles** (1,803 in service at the cut-off) with 1.08 drivers per vehicle. Pool cars are shared, so their drivers swap often; company cars almost never swap.
* **12 depots** across the Midlands and the Welsh borders. Warwick (HQ) is a pilot depot; Birmingham, Stoke-on-Trent and Nottingham run 24/7 emergency hubs (Nottingham is also a pilot depot). The others are Wolverhampton, Derby, Leicester, Worcester, Hereford, Shrewsbury, Wrexham and Telford. Hereford (1.8×), Wrexham (1.6×) and Shrewsbury (1.5×) have rural signal gaps.
* **Vehicle classes:**
  * Cars (24%): company car BEV 10%, PHEV 5% and petrol 3%, with private use taxed as BIK; pool car HEV 6%, business use only.
  * Vans (58%): small van 19%, electric van 12%, 3.5 t crew/welfare van 20%, 4x4 pickup 6%.
  * HGVs (18%): 7.5 t tipper 9%, 18 t jetter/tanker 6%, 26 t crane/grab 3%.
* **Asset register** (`fleet_asset_register`): usage policy, fuel type, CO2 g/km, electric range, P11D value, home charger, tachograph fitted and on-call eligibility. 9 vehicles are deliberately missing from it.
* **Period:** 1 Apr 2024 – 31 Mar 2026 (FY2024/25 and FY2025/26).
  * PAR-25 pilot from 2 Jun 2025 (WAR, NOT); fleet-wide from 1 Sep 2025.
  * Firmware 38.6 → 42.4 campaign from 6 Oct to 28 Nov 2025.
  * Freeze-thaw emergency season (Dec–Feb) with cold snaps.

## Raw exports (`data/raw/*.csv.gz`, Geotab-shaped)

The same Geotab-shaped files as the logistics project (device, user, HR roster, rule, trip daily, LogRecord quality, exception event, triage case log, fault data, DTC catalogue, locations, depots, weather, maintenance, device issues, replay candidates), plus:

| File | Shape |
|---|---|
| `fleet_asset_register` | Fleet administration register: vehicle, usage policy, fuel type, CO2 g/km, electric range, P11D, home charger, tachograph, on-call eligible, lease end |
| `geotab_trip_daily` (extra columns) | Private km, business km, on-call day flag, home / depot / public charging kWh and cost |
| `geotab_rule` | 30 rule-version rows (v1.0, pilot v2.0, fleet v2.0) with tickets CHG-3107 / CHG-3152 |
| `ref_locations` | 237 places: 12 depot yards, 19 noise hotspots (stale speed-map segments, junctions, rural lanes), 192 work-area cells, 13 motorway / trunk corridors |
| `ref_dtc_catalogue` | 22 codes, including EV-specific (12 V auxiliary battery, HV isolation, on-board charger) and PTO / hydraulic body faults |

## Injected data problems (found and fixed by `clean_transform.py`)

Vehicles missing from the asset register (policy inferred from class; BIK left blank), duplicate trip rows, 120 events from unregistered test devices, null-island (0,0) coordinates, swapped latitude/longitude, unassigned drivers (1.2% of active days, mostly vans), private-mode events with GPS withheld (65,553, mostly company cars), late-arriving records, and GPS gaps that depend on firmware and rural signal. See [05 Data quality report](05_data_quality_report.md).

## Alert simulation

For each candidate event the generator draws a metric ratio *r = metric / v2.0 threshold* from the context: vehicle class, powertrain, usage policy, on-call flag, PTO, tachograph mode, temperature, location type and weekday or weekend.

* **v1.0 fires** when *r ≥ v1/v2 threshold ratio*. Some genuine events are **invisible to v1.0**, for example a 3.5 t van at 58 mph on a single carriageway posted at 60.
* **v2.0 fires** when *r ≥ 1* (or, for ENG, any High/Critical fault) **and** no policy or context exemption applies.

| Rule | v1.0 | v2.0 (PAR-25) |
|---|---|---|
| SPD Speeding | Posted limit + 5 mph for 10 s, every vehicle | Applicable limit + 10% + 2 mph for 20 s; applicable = posted capped by vehicle-class limit (vans > 2 t and HGVs: 50 single / 60 dual); 11 stale segments corrected |
| HBR Harsh braking | 0.32 g, all vehicles | Cars 0.42 g, vans 0.38 g, HGVs 0.30 g; EV regenerative braking filtered |
| HAC Harsh acceleration | 0.28 g | Petrol / diesel 0.33 g; BEV cars and vans 0.42 g |
| SBT Seatbelt | 5 s at any speed | 30 s above 15 mph (site shuttles exempt) |
| COL Possible collision | 1.8 g | 2.5 g with ≥ 10 mph speed drop in 2 s (pothole, tipper-body and grab filter) |
| DHR Drivers' hours (HGV) | Ignition-on ≥ 4h30 without a 45-min ignition-off break | Tachograph DRIVING ≥ 4h30 without a qualifying break; PTO and other work excluded |
| PRV Out-of-policy private use | Any movement outside 07:00–18:00 Mon–Fri, every vehicle | Pool cars and commercial vehicles only, ≥ 10 miles outside working time; company cars and on-call engineers excluded |
| IDL Idling | 3 min | 5 min; PTO and first 10 min below 3 °C exempt |
| EVC EV left with insufficient charge | Assumes a 60-mile day vs 72% of remaining range | Planned route ≥ 90% of remaining range (OEM API state of charge) |
| ENG Engine / vehicle fault | Any MIL-on | ≥ 2 in 24 h or any High/Critical |

**Noise sources (examples):** company-car private use, early starts for planned jobs, on-call callouts, PTO on jetters/cranes/grabs, BEV instant torque, EV one-pedal regen, expired roadworks limits, junction stop-start, rural lanes and potholes, site shuttles, seatbelt sensor faults, welfare-van heaters and site power, cold-start de-icing, GPS drift.

**Triage queue.** A priority queue (High > Medium > Low, then oldest first). Analysts work 08:00–17:30 on weekdays with capacity for 1,200 reviews a day, 18% lower in August and December. There is no weekend cover, although three hubs run 24/7. Duplicates are auto-closed: 10.8% of alerts under v1.0, 2.8% under v2.0. SLA: High 4 h, Medium 24 h, Low 72 h.

**Safety score** = 100 − 12 × weighted *validated* events per 1,000 miles. Weights: speeding 1, harsh braking 0.8, harsh acceleration 0.5, seatbelt 1.2, collision 3, drivers' hours 1. Private use, idling, EV charge and engine faults are policy or asset events and are not scored.

**Reference factors (illustrative):**
* CO2e: DESNZ 2024 GHG factors (diesel 2.51279 kg/L, petrol 2.0844 kg/L, UK grid 0.20705 kg/kWh).
* Fuel: bunkered diesel £1.20/L and petrol £1.15/L, ex-VAT.
* Charging tariffs: home (reimbursed) 8.5p, depot 24.5p, public rapid 69p per kWh, ex-VAT.
* Company-car tax: HMRC 2025/26 BIK appropriate percentages, employer Class 1A NIC 15%.
* Analyst time: 2.5 minutes per review.
