#!/usr/bin/env python3
"""Stand-in 3D models for the parts JLC has none for.  uv run --with cadquery tools/make_models.py
RM2: 14.5 x 16.5 x 2.55 mm (rm2-datasheet.pdf), a board with a shield can, antenna end bare.
PC Card socket: Amphenol/FCI 95622 drawing: 54 wide, 3.3 thick, 10 deep, arms beside a 50.8 mm tongue."""
import os
import cadquery as cq
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib", "newton_card.3dshapes")

# RM2, footprint origin at the module centre of pads; module spans y -10.3 (antenna) .. +6.2
board = cq.Workplane("XY").box(14.5, 16.5, 0.8, centered=(True, True, False)).translate((0, 2.05, 0))
can = cq.Workplane("XY").workplane(offset=0.8).box(12.5, 10.5, 1.75, centered=(True, True, False)).translate((0, -0.4, 0))
cq.exporters.export(board.union(can), os.path.join(OUT, "RM2.step"))

# PC Card socket, footprint origin 4.5 mm in from the board's front edge (pads y -4..0).
# KiCad y is down, model y is up: board front edge at model y = +4.5, body beyond it.
body = cq.Workplane("XY").box(54.0, 4.0, 3.3).translate((0, 4.5 + 2.0, 0))          # mating block
arm = lambda x: cq.Workplane("XY").box(1.6, 6.0, 3.3).translate((x, 4.5 - 3.0, 0))  # beside the tongue
slot = cq.Workplane("XY").box(50.8, 6.2, 0.9).translate((0, 4.5 - 3.0, 0))          # where the PCB goes
conn = body.union(arm(-26.2)).union(arm(26.2)).cut(slot)
cq.exporters.export(conn, os.path.join(OUT, "PCMCIA_68_socket.step"))
print("wrote RM2.step, PCMCIA_68_socket.step")
