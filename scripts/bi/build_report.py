"""Build the Power BI report in PBIR format (+ a PBIR-Legacy fallback) from report_spec.PAGES.

Outputs (relative to powerbi/, Stem = config file_stem):
  <Stem>.pbip                      -> opens PBIR report + TMDL semantic model
  <Stem>.Report/definition/...     -> PBIR (report.json, pages/, visuals/)
  <Stem>_Legacy.pbip               -> fallback: same pages in PBIR-Legacy report.json
Both reports reference ../<Stem>.SemanticModel (byPath).
SYNTHETIC DATA - all companies are fictional.
"""
import json
import os
import shutil
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
import config as CFG  # noqa: E402
import report_spec as RS  # noqa: E402
from palette import RADIUS  # noqa: E402
from measures import M  # noqa: E402

PBI = os.path.join(ROOT, "powerbi")
STEM = CFG.P["file_stem"]
SM_NAME = STEM + ".SemanticModel"
THEME_SRC = os.path.join(PBI, "theme", CFG.P["theme_src"])
BASE_THEME_SRC = os.path.join(HERE, "CY24SU10.json")  # Microsoft base theme shipped with Desktop (CY24SU10)
THEME_FILE = CFG.P["theme_file"]

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/{}/{}/schema.json"
V_VISUAL, V_PAGE, V_REPORT, V_PAGES, V_VERSION = "2.2.0", "2.0.0", "3.0.0", "1.0.0", "1.0.0"
NS = uuid.UUID("1e9e2d97-3f54-4e7c-9b3c-566c74617261")


# ------------------------------------------------------------------ expression helpers
def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def s(text):
    return lit("'" + str(text).replace("'", "''") + "'")


def num(n):
    return lit(f"{n}D")


def b(v):
    return lit("true" if v else "false")


def solid(hexcol):
    return {"solid": {"color": s(hexcol)}}


def field_expr(f, source=None):
    ref = {"Source": source} if source else {"Entity": f["entity"]}
    return {f["kind"]: {"Expression": {"SourceRef": ref}, "Property": f["prop"]}}


def query_ref(f):
    return f"{f['entity']}.{f['prop']}"


# ------------------------------------------------------------------ model field check
def model_fields():
    inv = json.load(open(os.path.join(PBI, "_column_inventory.json")))
    cols = {t: set(c) for t, c in inv.items()}
    cols["Threshold Multiplier"] = {"Threshold Multiplier"}
    cols["_Stage_Triage"] = {"Stage", "Stage Order"}
    meas = {x[1] for x in M}
    return cols, meas


def check_field(f, cols, meas):
    if f["kind"] == "Measure":
        assert f["prop"] in meas, f"unknown measure {f['prop']}"
    else:
        assert f["prop"] in cols.get(f["entity"], set()), f"unknown column {f['entity']}[{f['prop']}]"


# ------------------------------------------------------------------ objects
def cf_objects(spec_objects):
    out = {}
    g = spec_objects.get("_cf_gradient")
    if g:
        sel = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}
        if g["container"] == "values":
            sel["metadata"] = "_Measures." + g["measure"]
        rule = {"FillRule": {"Input": field_expr(RS.Me(g["measure"])),
                             "FillRule": {"linearGradient2": {
                                 "min": {"color": {"Literal": {"Value": f"'{g['lo']}'"}}},
                                 "max": {"color": {"Literal": {"Value": f"'{g['hi']}'"}}},
                                 "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'asZero'"}}}}}}}
        out.setdefault(g["container"], []).append({"properties": {g["prop"]: {"solid": {"color": {"expr": rule}}}}, "selector": sel})
    mcs = spec_objects.get("_cf_measure") or []
    if isinstance(mcs, dict):
        mcs = [mcs]
    if mcs:
        sel = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}
        if mcs[0].get("metadata"):
            sel["metadata"] = mcs[0]["metadata"]
        props = {mc["prop"]: {"solid": {"color": {"expr": field_expr(RS.Me(mc["measure"]))}}} for mc in mcs}
        out.setdefault(mcs[0]["container"], []).append({"properties": props, "selector": sel})
    return out


def container_objects(v):
    vco = {}
    if v["title"]:
        vco["title"] = [{"properties": {"show": b(True), "text": s(v["title"]), "titleWrap": b(True)}}]
        if v.get("subtitle"):
            vco["subTitle"] = [{"properties": {"show": b(True), "text": s(v["subtitle"]), "titleWrap": b(True),
                                               "fontColor": solid(RS.SLATE), "fontSize": num(9)}}]
    else:
        vco["title"] = [{"properties": {"show": b(False)}}]
    if v["type"] == "textbox":
        bg = v.get("bg")
        vco["background"] = [{"properties": {"show": b(bool(bg)), **({"color": solid(bg), "transparency": num(0)} if bg else {})}}]
        vco["border"] = [{"properties": {"show": b(bool(bg)), **({"color": solid(RS.BORDER), "radius": num(RADIUS)} if bg else {})}}]
        vco["visualHeader"] = [{"properties": {"show": b(False)}}]
    if v.get("pill"):   # plum highlight pill with white text
        vco["background"] = [{"properties": {"show": b(True), "color": solid(RS.PLUM), "transparency": num(0)}}]
        vco["border"] = [{"properties": {"show": b(True), "color": solid(RS.PLUM), "radius": num(14)}}]
        vco["visualHeader"] = [{"properties": {"show": b(False)}}]
        vco["padding"] = [{"properties": {"top": num(0), "bottom": num(0), "left": num(6), "right": num(6)}}]
    if v.get("transparent"):
        vco["background"] = [{"properties": {"show": b(False)}}]
        vco["border"] = [{"properties": {"show": b(False)}}]
        vco["visualHeader"] = [{"properties": {"show": b(False)}}]
        vco["padding"] = [{"properties": {"top": num(0), "bottom": num(0)}}]
    return vco


def visual_objects(v):
    o = cf_objects(v["objects"])
    t = v["type"]
    if t == "textbox":
        paras = []
        for text, size, weight, color in v["text"]:
            paras.append({"textRuns": [{"value": text, "textStyle": {"fontFamily": "Segoe UI", "fontSize": size,
                                                                       "fontWeight": weight, "color": color}}]})
        o["general"] = [{"properties": {"paragraphs": paras}}]
    elif t == "card":
        o["labels"] = [{"properties": {"fontSize": num(v.get("card_font", 26)), "color": solid(v.get("card_color", RS.PLUM))}}]
        o["categoryLabels"] = [{"properties": {"show": b(False)}}]
    elif t == "slicer":
        o["data"] = [{"properties": {"mode": s("Dropdown")}}]
        if v.get("single"):
            o["selection"] = [{"properties": {"singleSelect": b(True), "strictSingleSelect": b(False)}}]
    if v.get("labels"):
        o["labels"] = [{"properties": {"show": b(True)}}]
    if v.get("axis"):
        (x0, x1), (y0, y1) = v["axis"]
        o["categoryAxis"] = [{"properties": {"start": num(x0), "end": num(x1), "showAxisTitle": b(False)}}]
        o["valueAxis"] = [{"properties": {"start": num(y0), "end": num(y1), "showAxisTitle": b(False)}}]
    if v.get("no_legend"):
        o["legend"] = [{"properties": {"show": b(False)}}]
    if t in ("lineChart", "lineClusteredColumnComboChart", "stackedAreaChart", "clusteredBarChart", "clusteredColumnChart",
             "hundredPercentStackedBarChart", "scatterChart", "columnChart", "barChart", "donutChart") and t != "donutChart":
        o.setdefault("legend", [{"properties": {"show": b(True), "position": s("Top")}}])
    return o


def projections(v):
    qs = {}
    for role, fields in v["roles"].items():
        projs = []
        for f in fields:
            p = {"field": field_expr(f), "queryRef": query_ref(f), "nativeQueryRef": f["prop"]}
            if f.get("label"):
                p["displayName"] = f["label"]
            if f["kind"] == "Column" and not f.get("inactive"):
                p["active"] = True
            projs.append(p)
        qs[role] = {"projections": projs}
    return qs


def visual_json(v, z, tab):
    vis = {"visualType": v["type"]}
    if v["roles"]:
        q = {"queryState": projections(v)}
        if v.get("sort"):
            q["sortDefinition"] = {"sort": [{"field": field_expr(f), "direction": d} for f, d in v["sort"]]}
        vis["query"] = q
    objs = visual_objects(v)
    if objs:
        vis["objects"] = objs
    vis["visualContainerObjects"] = container_objects(v)
    if v.get("sync"):
        vis["syncGroup"] = {"groupName": v["sync"], "fieldChanges": True, "filterChanges": True}
    vis["drillFilterOtherVisuals"] = True
    return {
        "$schema": SCHEMA.format("visualContainer", V_VISUAL),
        "name": v["name"],
        "position": {"x": v["x"], "y": v["y"], "z": z, "height": v["h"], "width": v["w"], "tabOrder": tab},
        "visual": vis,
    }


def dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def static_resources(report_dir):
    sr = os.path.join(report_dir, "StaticResources")
    os.makedirs(os.path.join(sr, "SharedResources", "BaseThemes"), exist_ok=True)
    os.makedirs(os.path.join(sr, "RegisteredResources"), exist_ok=True)
    shutil.copy(BASE_THEME_SRC, os.path.join(sr, "SharedResources", "BaseThemes", "CY24SU10.json"))
    shutil.copy(THEME_SRC, os.path.join(sr, "RegisteredResources", THEME_FILE))


def platform(report_dir, display, key):
    dump(os.path.join(report_dir, ".platform"), {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": display},
        "config": {"version": "2.0", "logicalId": str(uuid.uuid5(NS, key))}})


def pbip(name, report_folder):
    dump(os.path.join(PBI, name), {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0",
        "artifacts": [{"report": {"path": report_folder}}],
        "settings": {"enableAutoRecovery": True}})


# ------------------------------------------------------------------ PBIR
def build_pbir(cols, meas):
    rd = os.path.join(PBI, STEM + ".Report")
    if os.path.isdir(rd):
        shutil.rmtree(rd)
    d = os.path.join(rd, "definition")
    dump(os.path.join(rd, "definition.pbir"), {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": "../" + SM_NAME}}})
    platform(rd, STEM, "report-pbir")
    static_resources(rd)
    dump(os.path.join(d, "version.json"), {"$schema": SCHEMA.format("versionMetadata", V_VERSION), "version": "2.0.0"})
    dump(os.path.join(d, "report.json"), {
        "$schema": SCHEMA.format("report", V_REPORT),
        "themeCollection": {
            "baseTheme": {"name": "CY24SU10", "reportVersionAtImport": {"visual": "1.8.95", "report": "2.0.95", "page": "1.3.95"},
                          "type": "SharedResources"},
            "customTheme": {"name": THEME_FILE, "reportVersionAtImport": {"visual": V_VISUAL, "report": V_REPORT, "page": V_PAGE},
                            "type": "RegisteredResources"}},
        "objects": {"outspacePane": [{"properties": {"expanded": b(False)}}]},
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": THEME_FILE, "path": THEME_FILE, "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                     "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True},
        "annotations": [{"name": "synthetic_data_notice", "value": RS.FOOTER}],
    })
    order = []
    n_vis = 0
    for p in RS.PAGES:
        order.append(p["name"])
        pdir = os.path.join(d, "pages", p["name"])
        dump(os.path.join(pdir, "page.json"), {
            "$schema": SCHEMA.format("page", V_PAGE), "name": p["name"], "displayName": p["display"],
            "displayOption": "FitToPage", "height": RS.H, "width": RS.W,
            "objects": {"background": [{"properties": {"color": solid(RS.LIGHT), "transparency": num(0)}}]}})
        names = set()
        for i, v in enumerate(p["visuals"]):
            for fl in v["roles"].values():
                for f in fl:
                    check_field(f, cols, meas)
            assert v["name"] not in names, v["name"]
            names.add(v["name"])
            dump(os.path.join(pdir, "visuals", v["name"], "visual.json"), visual_json(v, (i + 1) * 1000, (i + 1) * 1000))
            n_vis += 1
    dump(os.path.join(d, "pages", "pages.json"), {"$schema": SCHEMA.format("pagesMetadata", V_PAGES),
                                                  "pageOrder": order, "activePageName": order[0]})
    pbip(STEM + ".pbip", STEM + ".Report")
    print(f"PBIR report: {len(order)} pages, {n_vis} visuals -> {rd}")


# ------------------------------------------------------------------ PBIR-Legacy (fallback)
def legacy_visual_config(v, z, tab):
    sv = {"visualType": v["type"], "drillFilterOtherVisuals": True}
    if v["roles"]:
        aliases, frm = {}, []
        for fl in v["roles"].values():
            for f in fl:
                if f["entity"] not in aliases:
                    base = (f["entity"].strip("_")[:1] or "t").lower()
                    a, k = base, 1
                    while a in aliases.values():
                        a, k = f"{base}{k}", k + 1
                    aliases[f["entity"]] = a
                    frm.append({"Name": a, "Entity": f["entity"], "Type": 0})
        sel, projs, colprops = [], {}, {}
        for role, fl in v["roles"].items():
            projs[role] = []
            for f in fl:
                qr = query_ref(f)
                item = {"queryRef": qr}
                if f["kind"] == "Column" and not f.get("inactive"):
                    item["active"] = True
                projs[role].append(item)
                if all(s_["Name"] != qr for s_ in sel):
                    sel.append({**field_expr(f, aliases[f["entity"]]), "Name": qr, "NativeReferenceName": f["prop"]})
                if f.get("label"):
                    colprops[qr] = {"displayName": f["label"]}
        pq = {"Version": 2, "From": frm, "Select": sel}
        if v.get("sort"):
            pq["OrderBy"] = [{"Direction": 1 if dirn == "Ascending" else 2, "Expression": field_expr(f, aliases[f["entity"]])}
                             for f, dirn in v["sort"]]
        sv["projections"] = projs
        sv["prototypeQuery"] = pq
        if colprops:
            sv["columnProperties"] = colprops
    objs = visual_objects(v)
    if objs:
        sv["objects"] = objs
    sv["vcObjects"] = container_objects(v)
    if v.get("sync"):
        sv["syncGroup"] = {"groupName": v["sync"], "fieldChanges": True, "filterChanges": True}
    return {"name": v["name"], "layouts": [{"id": 0, "position": {"x": v["x"], "y": v["y"], "z": z, "width": v["w"],
                                                                  "height": v["h"], "tabOrder": tab}}],
            "singleVisual": sv}


def build_legacy():
    rd = os.path.join(PBI, STEM + "_Legacy.Report")
    if os.path.isdir(rd):
        shutil.rmtree(rd)
    os.makedirs(rd)
    dump(os.path.join(rd, "definition.pbir"), {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/1.0.0/schema.json",
        "version": "1.0", "datasetReference": {"byPath": {"path": "../" + SM_NAME}, "byConnection": None}})
    platform(rd, STEM + "_Legacy", "report-legacy")
    static_resources(rd)
    cfg = {"version": "5.59", "themeCollection": {"baseTheme": {"name": "CY24SU10", "version": "5.61", "type": 2},
                                                   "customTheme": {"name": THEME_FILE, "version": "5.61", "type": 1}},
           "activeSectionIndex": 0, "defaultDrillFilterOtherVisuals": True,
           "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": 1, "useEnhancedTooltips": True,
                        "useDefaultAggregateDisplayName": True},
           "objects": {"outspacePane": [{"properties": {"expanded": b(False)}}]}}
    sections = []
    for i, p in enumerate(RS.PAGES):
        vcs = []
        for j, v in enumerate(p["visuals"]):
            z = (j + 1) * 1000
            vcs.append({"config": json.dumps(legacy_visual_config(v, z, z), ensure_ascii=False, separators=(",", ":")),
                        "filters": "[]", "height": float(v["h"]), "width": float(v["w"]), "x": float(v["x"]),
                        "y": float(v["y"]), "z": float(z)})
        sec_cfg = {"objects": {"background": [{"properties": {"color": solid(RS.LIGHT), "transparency": num(0)}}]}}
        sections.append({"config": json.dumps(sec_cfg, separators=(",", ":")), "displayName": p["display"], "displayOption": 1,
                         "filters": "[]", "height": float(RS.H), "name": p["name"], "ordinal": i,
                         "visualContainers": vcs, "width": float(RS.W)})
    report = {"config": json.dumps(cfg, separators=(",", ":")), "layoutOptimization": 0,
              "resourcePackages": [
                  {"resourcePackage": {"disabled": False, "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": 202}],
                                       "name": "SharedResources", "type": 2}},
                  {"resourcePackage": {"disabled": False, "items": [{"name": THEME_FILE, "path": THEME_FILE, "type": 201}],
                                       "name": "RegisteredResources", "type": 1}}],
              "sections": sections}
    dump(os.path.join(rd, "report.json"), report)
    pbip(STEM + "_Legacy.pbip", STEM + "_Legacy.Report")
    print(f"PBIR-Legacy fallback report: {len(sections)} pages -> {rd}")


if __name__ == "__main__":
    c, m_ = model_fields()
    build_pbir(c, m_)
    build_legacy()
