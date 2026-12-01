# 03 Daily alert triage runbook

How the fleet data analyst works the Geotab exception queue each morning, using the **Alert Triage Control Room** page. In a mixed fleet, the first question for any alert is **which vehicle and which policy**.

| Time | Step | Dashboard element |
|---|---|---|
| 08:00 | Check the open backlog and any overnight or weekend SLA breaches (24/7 emergency hubs at BHM, STK and NOT). Clear High-severity alerts first (4 h SLA). | KPI band: *Open backlog*, *SLA met*; Severity slicer = High |
| 08:15 | Work the queue by rule. For each alert, confirm the **cause** (metric, duration, applicable speed limit for the vehicle class, temperature, PTO, tachograph mode) and the **location** (map / worklist). | Queue by rule, alert map, location worklist |
| | **Policy check:** company car (private use allowed, GPS withheld in private mode), pool car (business only), commercial vehicle, or engineer on the on-call rota? | Vehicle class slicer; `usage_policy` on the vehicle |
| | Known noise (stale speed-map segment, site shuttle, welfare-van heater, regen braking)? Close it as a false positive and tag the noise source. | Noise source tags feed the Rule tuning page |
| | Genuine? Escalate to the driver's **line manager** with the evidence. Drivers'-hours infringements also go to the **transport manager**, and pool-car private use to **HR/payroll**. | Funnel stage 5 *Escalated to LM* |
| 11:00 | Data checks: devices not reporting, firmware 38.6 stragglers, unassigned driver IDs, vehicles missing from the asset register (policy-aware rules depend on it). | Data Quality page: device worklist |
| Weekly | Review top false-positive rules, classes and locations with the Geotab team; test changes with the what-if replay; pilot at one or two depots under a change ticket. | Rule tuning page |
| Monthly | Report validated safety scores, drivers' hours, SLA, EV share and charging cost, pool-car use, BIK/Class 1A and inspections. | Executive overview, Driver safety, Vehicle health |

**Principles:** score drivers only on analyst-validated events; never share names (pseudonymised DRV- keys); respect company-car private mode; use only a yes/no on-call flag from HR; keep an audit trail of every triage decision.
