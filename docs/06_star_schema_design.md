# 06 Star schema design

Constellation schema with conformed dimensions, the same design as the logistics project. In Power BI it has **21 tables, 27 relationships** (all many-to-one, fact → dimension, single direction), fact-side keys are hidden, and all measures live in a `_Measures` table.

## Facts

| Fact | Grain | Dimensions |
|---|---|---|
| `fact_trip_daily` (1,300,855 rows) | In-service vehicle × day, including private miles, business miles, on-call flag, home / depot / public charging kWh and cost | date, vehicle, depot, driver |
| `fact_exception` (429,656) | Alert | date, rule, vehicle, depot, driver, location, DTC |
| `fact_queue_daily` (64,769) | Date × rule × depot | date, rule, depot |
| `fact_fault` (4,888) | DTC event | date, vehicle, depot, DTC |
| `fact_dq_issue` (91,465) | DQ issue | date, vehicle, depot |
| `fact_maintenance` (4,384) | Vehicle × inspection type (snapshot 31 Mar 2026) | vehicle, depot |
| `fact_weather_daily` | Depot × day | date, depot |
| `fact_rule_whatif` (13,960) | Rule × month × ratio bucket × genuine × noise source | rule |

## Dimensions
* `dim_date`: Calendar hierarchy Year > Quarter > Month > Day; `is_working_day`; `rule_period` with sort order.
* `dim_depot`: pilot flag, lat/long.
* `dim_vehicle`: the Geotab device joined to the **fleet asset register**. It holds class, group (Car / LCV / HGV), powertrain, fuel type, usage policy, CO2 g/km, electric range, P11D, BIK rate / band / value, Class 1A NIC, home charger, tachograph fitted, on-call eligible and firmware.
* `dim_driver`: pseudonymised key, employment, tenure; plus UNASSIGNED.
* `dim_rule`, `dim_rule_version`.
* `dim_location`: lat/long, type, known hotspot; plus L-PRIVATE for company-car private mode.
* `dim_dtc`.

## Helper tables
* `Threshold Multiplier`: 0.50–2.00 in 0.05 steps, a disconnected what-if slicer.
* `_Stage_Triage`: 5 funnel stages.
* `ref_kpi_targets`, `ref_privacy_controls`: the privacy register includes the *Third-party feeds* control for the policy register, on-call rota and tachograph.

## Design choices
* The asset register is merged into `dim_vehicle` rather than kept as a separate table, so policy-aware measures (pool-car use, company-car private share, BIK) are simple filters on one dimension.
* Company-car tax measures (`BIK Value (annual)`, `Class 1A NIC (annual)`) iterate over active company cars in `dim_vehicle`. They respond to vehicle slicers but describe the fleet at the cut-off, not a period.
* Charging is stored by location on the daily trip fact, so the cost of charging at home, at the depot and on public networks can be compared in any slice.
* Tableau uses 23 flat, pre-aggregated extracts with shared field names (Month, Depot, Vehicle Class, Rule). Three are specific to this project: fleet mix / EV / private use, charging by location, and company cars.
