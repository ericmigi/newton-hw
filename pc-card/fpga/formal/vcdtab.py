#!/usr/bin/env python3
"""Print chosen signals of an sby counterexample VCD, one row per step.
usage: vcdtab.py trace.vcd sig[,sig...] [first_step]      (names without scope, e.g. armed,wr_go,m2h_r)"""
import sys, re
def main():
    path, want = sys.argv[1], sys.argv[2].split(",")
    first = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    ids, val, rows, t = {}, {}, [], 0
    for line in open(path):
        w = line.split()
        if not w: continue
        if w[0] == "$var":
            name = w[4].split(".")[-1]          # flattened names look like dut.armed
            if name in want and name not in ids.values(): ids[w[3]] = name
        elif w[0][0] == "#":
            if val: rows.append((t, dict(val)))
            t = int(w[0][1:])
        elif w[0][0] == "b" and len(w) == 2 and w[1] in ids: val[ids[w[1]]] = w[0][1:]
        elif w[0][0] in "01xz" and w[0][1:] in ids: val[ids[w[0][1:]]] = w[0][0]
    rows.append((t, dict(val)))
    fmt = lambda v: v if len(v) == 1 or set(v) - set("01") else "%x" % int(v, 2)
    print("step " + " ".join(want))
    last = None
    for t, v in rows:
        step = t // 10
        if t % 10 or step < first: continue      # smtbmc writes one step per 10 time units
        r = " ".join(fmt(v.get(s, "?")).rjust(len(s)) for s in want)
        print("%4d %s" % (step, r) if r != last else "%4d   \"" % step)
        last = r
main()
