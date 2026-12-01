#!/usr/bin/env bash
# Rebuild the SYNTHETIC dataset, docs and BI artefacts from scratch (about 2 minutes).
# FLEET_PROFILE=mixed bash scripts/run_all.sh   -> Option C (mixed vans / HGVs / company cars)
set -euo pipefail
cd "$(dirname "$0")/.."
PY=$(command -v python3 || command -v python)
"$PY" scripts/generate_data.py            # -> data/raw/*.csv.gz  (Geotab-shaped exports with injected DQ issues)
"$PY" scripts/clean_transform.py          # -> data/processed/*.csv + docs/05_data_quality_report.md
"$PY" scripts/eda_validate.py             # -> reports/findings.json + reports/figures/*.png
"$PY" scripts/bi/build_semantic_model.py  # -> powerbi/<Stem>.SemanticModel (TMDL), Model.dax, queries/*.pq
"$PY" scripts/bi/build_report.py          # -> powerbi/<Stem>.Report (PBIR) + _Legacy fallback
"$PY" scripts/bi/build_tableau_data.py    # -> tableau/data/tb_*.csv (pre-aggregated)
"$PY" scripts/bi/build_tableau.py         # -> tableau/<Stem>.twb + .twbx + interactivity_report.txt
"$PY" scripts/build_docs.py               # -> data/sample, docs/04_data_dictionary.md, docs/07_kpi_catalogue.md
