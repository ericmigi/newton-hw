#!/usr/bin/env python3
"""Fail unless KiCad's netlist of the schematic says exactly what gen_sch.py's table says.
(Labels sit on pin ends, so two symbols placed on top of each other would short nets silently.)"""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
want = {}
for p in json.load(open(os.path.join(ROOT, "build", "parts.json"))):
    for pin, net in p["nets"].items():
        if net: want[(p["ref"], pin)] = net
text = open(os.path.join(ROOT, "build", "newton-card.net")).read()
got = {}
for net in re.split(r'\(net\s+\(code', text.split("(nets", 1)[1])[1:]:
    name = re.search(r'\(name "([^"]*)"\)', net).group(1).lstrip("/")
    for ref, pin in re.findall(r'\(node\s+\(ref "([^"]+)"\)\s+\(pin "([^"]+)"\)', net):
        got[(ref, pin)] = name
names = json.load(open(os.path.join(ROOT, "build", "pinnames.json")))
bad = 0
for (ref, key), net in sorted(want.items()):
    pins = [key] if (ref, key) in got else names.get(ref, {}).get(key, [])
    for pin in pins:
        if got.get((ref, pin)) != net:
            print(f"{ref}.{pin}: want {net}, schematic has {got.get((ref, pin))}"); bad += 1
    if not pins:
        print(f"{ref}.{key}: not in netlist"); bad += 1
groups = {}
for k, n in got.items(): groups.setdefault(n, set()).add(k)
print(f"{len(want)} pins checked, {bad} wrong")
sys.exit(1 if bad else 0)
