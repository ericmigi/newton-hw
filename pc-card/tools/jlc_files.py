#!/usr/bin/env python3
"""Files for a JLCPCB order, from the routed board:  python3 tools/jlc_files.py [name]   -> build/jlc/
  <name>-gerbers.zip   Gerbers and drill files
  <name>-bom.csv       Comment, Designator, Footprint, LCSC Part #   (parts with no LCSC number are left out)
  <name>-cpl.csv       Designator, Mid X, Mid Y, Layer, Rotation     (KiCad's angles: check JLC's placement
                       preview before paying; polarised parts and ICs are where a rotation can be wrong)
Refuses to run unless DRC is clean (no errors, nothing unconnected)."""
import collections, csv, json, os, subprocess, sys, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KC = os.environ.get("KICAD_CLI", os.path.expanduser("~/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"))
name = sys.argv[1] if len(sys.argv) > 1 else "newton-card"
pcb, out = os.path.join(ROOT, "newton-card.kicad_pcb"), os.path.join(ROOT, "build", "jlc")
def run(*a): subprocess.run([KC, *a], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

drc = os.path.join(ROOT, "build", "drc-jlc.json")
subprocess.run([KC, "pcb", "drc", "--severity-all", "--format", "json", "-o", drc, pcb], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
d = json.load(open(drc))
errors = [v for v in d.get("violations", []) if v["severity"] == "error"]
assert not errors and not d.get("unconnected_items"), f"DRC: {len(errors)} errors, {len(d.get('unconnected_items', []))} unconnected"

g = os.path.join(out, "gerber"); os.makedirs(g, exist_ok=True)
for f in os.listdir(g): os.remove(os.path.join(g, f))
run("pcb", "export", "gerbers", "-o", g + "/", "--subtract-soldermask", "--no-x2", "--layers",
    "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts", pcb)
run("pcb", "export", "drill", "-o", g + "/", "--format", "excellon", "--excellon-separate-th", "--excellon-units", "mm", pcb)
with zipfile.ZipFile(os.path.join(out, name + "-gerbers.zip"), "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(os.listdir(g)): z.write(os.path.join(g, f), f)

parts = [p for p in json.load(open(os.path.join(ROOT, "build", "parts.json"))) if p["lcsc"]]
rows = collections.defaultdict(list)
for p in parts: rows[(p["value"], p["fp"].split(":")[-1], p["lcsc"])].append(p["ref"])
with open(os.path.join(out, name + "-bom.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
    for (value, fp, lcsc), refs in sorted(rows.items(), key=lambda kv: kv[1][0]): w.writerow([value, ",".join(refs), fp, lcsc])

pos = os.path.join(out, "pos.csv")
run("pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "front", "--exclude-dnp", "-o", pos, pcb)
fitted, placed = {p["ref"] for p in parts}, 0
with open(pos) as f, open(os.path.join(out, name + "-cpl.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    for r in csv.DictReader(f):
        if r["Ref"] in fitted:
            w.writerow([r["Ref"], r["PosX"], r["PosY"], "Top", r["Rot"]]); placed += 1
os.remove(pos)
assert placed == len(fitted), f"placement file has {placed} of {len(fitted)} parts"
print(f"{out}: gerbers, BOM with {len(rows)} lines, placement for {placed} parts")
print("not from JLC (fit by hand):", sorted(p["ref"] for p in json.load(open(os.path.join(ROOT, "build", "parts.json"))) if not p["lcsc"] and not p["ref"].startswith("#")))
