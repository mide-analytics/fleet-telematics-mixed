# 08 Dashboard specs

Both tools have the same six pages in the same order, theme and headline numbers. The theme is "Plum & Sky": background #F0F9FF, white cards with #E2E8F0 borders, plum #351049, sky #5CCBF5, pale blue #BDEAFB, lavender #D3A8EC, violet #A751D9. The shared builders are `scripts/bi/build_report.py` and `scripts/bi/build_tableau.py`. The page content comes from `scripts/profiles/mixed_report.py` (Power BI) and `scripts/profiles/mixed_tableau.py` (Tableau).

## Interactivity

| | Power BI | Tableau |
|---|---|---|
| Global filters | Synced slicers: Rule period, Year, Depot, Vehicle class (plus page slicers: Rule, Severity, Employment, DTC severity, What-if threshold) | Quick filters on each page's primary data source: Month range, Depot, Vehicle class, Rule (where present) |
| Click-to-filter | Default cross-filter / cross-highlight between all visuals | 8 dashboard filter actions matched by field name (Depot, Rule, Vehicle Class, System) |
| Drill-down | Monthly trends: Year > Quarter > Month (weekly visuals add Week) | Year > Quarter headers with + to Month; drill paths System > Fault, Rule Category > Rule, Depot Group > Depot, Vehicle Group > Vehicle Class |
| What-if | `Threshold Multiplier` slicer (50–200%) drives What-if alerts, FP rate, capture and vs-live cards | No parameter: *What-if by rule* bars at 0.8x / 1.0x / 1.2x of live plus a fleet summary table (alerts / month, FP rate, genuine capture, vs live), pre-computed from the replay |
| Map | Scatter chart on location longitude/latitude with Midlands axes (no Azure Maps dependency) | Map on Latitude/Longitude geographic roles |

`tableau/interactivity_report.txt` lists exactly which sheets each quick filter and action reaches.

## Pages

**1 Executive overview.**
* KPIs: vehicles in service, utilisation, battery-electric share of fleet (with share of miles), safety score, alerts per day, FP rate.
* Visuals: alerts by outcome per month; KPI scorecard (Power BI); FP rate by period (Tableau); fleet mix by vehicle group and fuel type; safety by depot.
* Narrative: WHAT CHANGED / WHY IT MATTERS / ACTION.

**2 Alert triage control room.**
* KPIs: alerts raised, open backlog, SLA met, hours to triage, genuine per day, escalated to LM.
* Visuals: alert map; queue by rule; triage funnel; backlog vs SLA breaches; SLA by day raised; top-locations worklist.

**3 False positives & rule tuning.**
* KPIs: FP rate before and after, genuine detection retained, hours saved (Tableau adds a what-if summary table at 80/100/120% of live).
* Visuals: FP rate by rule; depot × rule heatmap; noise sources (led by company-car private use); Warwick & Nottingham pilot vs others; what-if cards (Power BI slicer) or what-if summary table at 80/100/120% (Tableau); replay curve; rule version log (Power BI) or what-if by rule at 80/100/120% (Tableau).

**4 Driver safety.**
* KPIs: safety score, genuine events / 1k mi, speeding / 1k mi, harsh braking (Power BI), **drivers'-hours infringements per 1,000 HGV-days** (with alert rate), high-risk drivers (validated and raw).
* Visuals: events per 1k mi by type (incl. private use); depot scorecard incl. drivers' hours; validated vs raw score; driver scorecard (Power BI) or risk bands + lowest 20 (Tableau); genuine events per 1k mi by vehicle class (Power BI) or safety score by class (Tableau).

**5 Data quality & governance.**
* KPIs: DQ score, GPS completeness, gap hours, duplicates, devices with issues or unassigned days, pseudonymised coverage or issues logged.
* Visuals: completeness by firmware (38.6 vs 42.4); issues by type; gap by depot (rural depots); device worklist; UK GDPR control register incl. company-car private mode and third-party feeds.

**6 Vehicle health & operations.**
* KPIs: DTC events, company-car private miles share (Power BI) or overdue inspections, EV charging pence per mile (vs diesel van), Class 1A NIC, PHEV real-world mpg.
* Visuals: DTC heatmap; top fault codes; inspection status by type (DVSA, PMI, tachograph, LOLER, PSSR, HV battery, pool-car checks); kWh by charging location per month; Class 1A NIC per company car by fuel; utilisation by class.

## Label and layout rules
Same rules as the logistics project:
* Use top-N or sorted bars instead of crowded labels; compact £ formats.
* No data labels on stacked, dense scatter or heatmap visuals.
* Show legends only where colour carries a category.
* Fixed colours for vehicle group, fuel type and charging location.
* No dimensions on the Tableau tooltip shelf.
