---
summary: Table remote shield PCB (KS5016 ESP32 UNO shield, 2in TFT, joystick, 3 buttons, UWB tag power-only) - KiCad schematic, caliper measurements, floorplan v3, gen_pcb.py placed board verified by check_pcb.py; H1 dropped; Airlock blocks KiCad Python so routing goes to a custom router; status migrated to per-user folders.
branch: table-remote-pcb
---
# 2026-12-07 21:02 (shlomi.schwartz) - Table remote PCB: board placed and verified, routing next

- **Completed:**
  - New project `hardware/table-remote-pcb/`: a shield on top of the Keyestudio ESP32 PLUS (KS5016,
    UNO shape) that carries the Pocket Arcade parts (2" ST7789 TFT J1 on an 8.5 mm female header,
    joystick J2 on a straight 1x5 male header, SW1 BACK / SW2 SELECT / SW3 ALT) plus the Gen2 UWB
    tag U2 (power only) with C1 10 uF and C2 100 nF. Shield 137 x 72 mm, corner radius 3.
  - Pipeline, all generated from `design.py` (parts and nets) and `layout.py` (placement):
    `gen_schematic.py` -> `check_netlist.py` -> `gen_pcb.py` -> `check_pcb.py`. Full command and the
    parts/connections tables are in the folder README.
  - Caliper measurements of the real parts in `measurements.json` (via `measure.html`); floorplan v3
    printed 1:1 and checked with the real parts.
  - `gen_pcb.py` writes `table-remote.kicad_pcb` (parts placed, nets from the exported netlist),
    the project footprints in `table_remote.pretty` and `fp-lib-table`; Edge.Cuts with arcs, a tag
    keep-out and an ESP32 antenna keep-out, F.Fab pin labels and part outlines.
  - `check_pcb.py`: DRC with schematic parity (0 problems; 32 unconnected = not routed yet), all 72
    Excellon drill hits matched to the layout, 38 pad nets and 47 pin positions checked, and the
    1:1 print `exports/table-remote-pcb-1to1.pdf`. The user passed the paper check.
  - Migrated `.ai-playground/project-status/` to per-user folders (old sessions moved from
    `users/shlomi/` to `users/shlomi.schwartz/`).
- **Key decisions:**
  - KS5016 header footprint is a project footprint (`table_remote:KS5016_Shield_Headers`): KiCad's
    `Module:Arduino_UNO_R3` pads transposed, `ks_point(fx, fy) = (36.89 + fy, 27.94 + fx)`, because
    the real board is that footprint's mirror.
  - J2 pin 1 = joystick Y, on the left (matches design.py and the module).
  - Tag notch 10.5 mm deep (tag power pads start at 12.11 mm), plus a 1.5 mm copper keep-out strip.
  - H1 (KS5016 hole by pin 32, SCL) dropped: the KS female header ends 2.29 mm from its centre and
    the screw head touched pad 32. Only the two front UNO holes are used (plus the DC-jack hole was
    already dropped for the jack notch).
  - Tag bottom pads 8 and 9 are holding pads only (both NC); only pins 1 GND and 16 VCC carry nets.
  - Mounting holes are board-only (gen_pcb), removed from the schematic.
  - Routing: the user chose a custom router script (stdlib Python 3.12, `route_pcb.py`, not written
    yet) over Freerouting, because KiCad's Python is blocked (below).
- **Discoveries / gotchas:**
  - Airlock (company app allowlist) kills KiCad's bundled Python (exit 137). Do not try to bypass it.
    So no pcbnew scripting and no DSN/SES export for Freerouting.
  - `kicad-cli` must be started through `/bin/sh`; spawning it directly from Python gets SIGKILL.
    `check_netlist.run_kicad` does this.
  - KiCad is quarantined and runs from an AppTranslocation path; the global fp-lib-table points
    there only while the GUI is open. With KiCad closed, DRC reports `lib_footprint_issues`;
    `check_pcb.py` skips that check.
  - The schematic's symbol uuids change on every rebuild, so always regenerate the board after the
    schematic; regenerating the board erases tracks; `gen_schematic.py` rewrites `.kicad_pro`.
  - KiCad 10.0.8 board format notes (pad nets by name, zone/keepout syntax, `pcb upgrade --force` to
    normalize) are in the plan for the router below.
- **Router plan (next session):** 0.25 mm grid, 2 layers, obstacle maps per radius class (signal,
  power, via); pads inflated by 0.25 clearance, board edge 0.5, holes plus screw-head radius on both
  layers, keep-outs, tag body on F.Cu except pads 1 and 16. A* with 8 directions, turn penalty and
  via cost; Prim-like net trees. Signals 0.3 mm, power 0.5 mm, vias 0.8/0.4. SW duplicate pads via
  `duplicate_pad_numbers_are_jumpers yes`. GND pour on B.Cu filled by
  `kicad-cli pcb drc --refill-zones --save-board`.
- **Tests:** `check_netlist.py` and `check_pcb.py` pass (0 problems); `layout.py` 111 parts, 0
  problems; ruff (E,W,F,I,N,UP,B,C4,SIM, line 100) and `mypy --strict` clean on gen_pcb, check_pcb,
  layout, design, gen_schematic.
