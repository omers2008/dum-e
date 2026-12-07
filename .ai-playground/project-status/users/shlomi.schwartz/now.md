# Now: shlomi.schwartz

## Current Status
**Current Phase:** Table remote shield PCB: board placed and verified, routing next
**Active Branch:** `table-remote-pcb` (from `main`, pushed to `origin`)

### What We're Working On Now
- Table remote PCB in `hardware/table-remote-pcb/`: board placed by `gen_pcb.py`, `check_pcb.py` 0 problems, paper check passed. Not routed (32 unconnected). | shlomi.schwartz/2026-12-07-2102
- Next: write `route_pcb.py`, a custom router in stdlib Python 3.12 (KiCad's Python is blocked by Airlock). Plan in the session file. | shlomi.schwartz/2026-12-07-2102
- Before ordering: confirm tag pin 1 (GND) on the physical tag; a swap reverses its supply. | shlomi.schwartz/2026-12-07-2102
- Anchor scanner v2 (`cad/anchor-scanner-v2/`) is ready to print but blocked on a 180 deg positional SG90. | s5
- Anchor bring-up waits on a CH340 adapter (Makerfabs says set it up via CH340; they sold us a CP2102). | ref, s4

### Active Side Quests
- Untracked and not committed: `cad/`, `colorfigures/`, `docs/tank-shopping-list.md`, `.claude/`, `.playwright-cli/`, `*.stl` in the repo root; ask before committing. | s5
- Tag mount design is parked behind the scanner. | s4, s5

## TODO - Upcoming Tasks

### High Priority
- [ ] Write `hardware/table-remote-pcb/route_pcb.py` (grid A* router, 2 layers), add the B.Cu GND pour, rerun `check_pcb.py` until 0 unconnected. | shlomi.schwartz/2026-12-07-2102
- [ ] Print the routed board 1:1 and recheck with the real parts; check tag pin 1 polarity on the physical tag. | shlomi.schwartz/2026-12-07-2102
- [ ] Export Gerbers and order the board (once). | shlomi.schwartz/2026-12-07-2102
- [ ] Get a 180 deg positional SG90 (current one is 360 deg continuous). | s5
- [ ] Measure: anchor PCB thickness, plug size, horn height over the spline, SG90 wire exit, car plate hole spacing; update `cad/anchor-scanner-v2/build_parts.py`, rebuild, rerun `verify_fit.py`. | s5
- [ ] Print `exports/head_print.stl` (upright) and `exports/bracket_print.stl` (foot down); test slide-in, plug lock and swing. | s5
- [ ] Buy a CH340 USB-TTL adapter (or get Makerfabs to clarify first). | ref
- [ ] With CH340: install CH341 driver, wire anchor (red -> 5V, black -> GND, green anchor TXD -> adapter RXD, yellow anchor RXD -> adapter TXD). | s3
- [ ] Makerfabs Assistant: `UWB Product -> AOA Series -> Dev Board`, CH340 COM port, 115200; record mode/config used. | s3
- [ ] Then read raw serial and look for 81-byte `0x2A ... 0x23` frames; if silent, power the tag and retest. | ref

### Medium Priority
- [ ] Write frame parser for the 81-byte positioning frame. | ref
- [ ] Heartbeat monitor POC: serial reader + live view (anchor alive, frame rate, checksum state, per-tag distance/angle). | s1
- [ ] Bring up the tag with the anchor and confirm real distance/angle values.
- [ ] ESP32 scan logic: sweep the servo, read AoA, turn toward the tag. | s5
- [ ] Design a 3D-printed tag mount: use Tag Dimensions in status.md, review `cad/tag-mount-v3/README.md` first. | s4
- [ ] Check which box (anchor/tag) is marked on each module label. | ref

### Parked Ideas
- Hollow-axis scanner (cable down the true rotation axis): head on a fixed hollow post, SG90 drives it 1:1 via m1.5 x 26T gears; 25/25 fit checks. Costs: +6 mm height, 3 printed parts, gear play, needs a clip so the head cannot lift off. Files: `cad/anchor-scanner-v2/hollow_axis.py`, `verify_hollow.py`, `hollow.html`. Parked for the strain-relief option.
- Full positioning/auto-follow demo (the Gen2 kit is built for follow-me robots).
- Fruit fly connectome as a "roam" behavior (see `ideas\nice to have`, added by omers2008).

## How to Resume
1. `git checkout table-remote-pcb`; read `hardware/table-remote-pcb/README.md` and the session file `users/shlomi.schwartz/sessions/2026-12-07-2102-table-remote-pcb-board-placement.md` (router plan).
2. Close KiCad, then from `hardware/table-remote-pcb/` confirm the baseline: `uv run --python 3.12 check_pcb.py` (expect 0 problems, 32 unconnected).
3. Write `route_pcb.py` (it edits `table-remote.kicad_pcb` after `gen_pcb.py`; a board rebuild erases tracks, so routing must rerun after it). Lint with `uvx ruff check --select E,W,F,I,N,UP,B,C4,SIM --line-length 100` and `uvx mypy --strict`.
4. Never try to run KiCad's bundled Python (Airlock blocks it); use `kicad-cli` through `/bin/sh`.
