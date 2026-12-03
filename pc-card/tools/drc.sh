#!/bin/sh
# DRC summary: tools/drc.sh [extra kicad-cli args]
cd "$(dirname "$0")/.."; KC=${KICAD_CLI:-$HOME/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli}
$KC pcb drc --severity-all --format json "$@" -o build/drc.json newton-card.kicad_pcb 2>&1 | grep -v Fontconfig
python3 - <<'P'
import json,collections
d=json.load(open('build/drc.json')); c=collections.Counter(); ex={}
for sec in ('violations','unconnected_items','schematic_parity'):
    for v in d.get(sec,[]):
        k=(sec[:5],v['severity'],v['type']); c[k]+=1
        ex.setdefault(k,[]).append(' | '.join(i['description'][:60] for i in v['items']))
for k,n in c.most_common(): print(n,*k); [print('     ',e) for e in ex[k][:int(__import__('os').environ.get('N','3'))]]
P
