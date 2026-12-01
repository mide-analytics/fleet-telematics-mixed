"""Validate the Power BI Project against the published Microsoft JSON schemas.

Needs a local clone of https://github.com/microsoft/json-schemas (pass its path, default /tmp/json-schemas)
and optionally the report-theme schema from microsoft/powerbi-desktop-samples.
Every JSON file's "$schema" URL is resolved to the local clone and validated (Draft-07, all $refs resolved).
"""
import glob
import json
import os
import sys

from jsonschema import Draft7Validator
from referencing import Registry, Resource

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CLONE = sys.argv[1] if len(sys.argv) > 1 else "/tmp/json-schemas"
THEME_SCHEMA = sys.argv[2] if len(sys.argv) > 2 else None
PREFIX = "https://developer.microsoft.com/json-schemas/"

resources = []
for p in glob.glob(os.path.join(CLONE, "**", "*.json"), recursive=True):
    rel = os.path.relpath(p, CLONE).replace(os.sep, "/")
    try:
        doc = json.load(open(p, encoding="utf-8"))
    except Exception:
        continue
    if not isinstance(doc, dict):
        continue
    resources.append((PREFIX + rel, Resource.from_contents(doc, default_specification=__import__("referencing.jsonschema").jsonschema.DRAFT7)))
registry = Registry().with_resources(resources)

files = [f for f in glob.glob(os.path.join(ROOT, "powerbi", "**", "*"), recursive=True)
         if os.path.isfile(f) and (f.endswith((".json", ".pbir", ".pbip", ".pbism")) or os.path.basename(f) == ".platform")]
files += glob.glob(os.path.join(ROOT, "powerbi", "**", ".platform"), recursive=True)
files = sorted(set(files))
ok = bad = skipped = 0
for f in files:
    doc = json.load(open(f, encoding="utf-8"))
    url = doc.get("$schema") if isinstance(doc, dict) else None
    if not url or not url.startswith(PREFIX):
        skipped += 1
        continue
    schema = registry.contents(url)
    errs = list(Draft7Validator(schema, registry=registry).iter_errors(doc))
    if errs:
        bad += 1
        print("INVALID", os.path.relpath(f, ROOT))
        for e in errs[:8]:
            print("   ", "/".join(map(str, e.absolute_path)), "->", e.message[:300])
    else:
        ok += 1
print(f"schema-validated OK: {ok}, invalid: {bad}, files without a Microsoft $schema (theme/legacy/inventory): {skipped}")

if THEME_SCHEMA:
    ts = json.load(open(THEME_SCHEMA, encoding="utf-8"))
    for f in glob.glob(os.path.join(ROOT, "powerbi", "**", "*Fortune500.json"), recursive=True) + \
            glob.glob(os.path.join(ROOT, "powerbi", "theme", "*_theme.json")):
        errs = list(Draft7Validator(ts).iter_errors(json.load(open(f, encoding="utf-8"))))
        print("theme", os.path.relpath(f, ROOT), "OK" if not errs else f"{len(errs)} errors: {errs[0].message[:200]}")
sys.exit(1 if bad else 0)
