# Project Status Document

## Overview
**Project Name:** dum-e
**Purpose:** UWB (ultra-wideband) positioning project using a Makerfabs MaUWB_AOA Gen2 Anchor + Tag pair. First milestone: connect the anchor to the laptop and prove it works with a heartbeat monitor POC. End goal: anchor on a small 4WD robot car (ESP32) that finds and follows the tag.
**Tech Stack:** Python (uv, pyserial) on macOS/Windows. Hardware: MaUWB_AOA Gen2 Anchor (STM32F103 + DW3000), Gen2 Tag module (JL-U2-CA), USB-UART adapter, SG90 servo, ESP32 car. CAD: build123d scripts (current), Onshape (earlier), three.js viewer; PLA on Ender-3 V3 SE.

---

## Team Status
Per-person state lives in `users/<user>/now.md` (phase, branch, focus, blockers, TODOs, how to
resume); only that user edits it. Session history is one file per session in
`users/<user>/sessions/<YYYY-MM-DD-HHMM>-<slug>.md`, written once and never edited. `<user>` is the
local part of the git author email. A Ref like `dev1/2026-11-01-1430` names a session
file. Legacy Refs from before the split resolve by glob: `s120` -> `users/*/sessions/*-s120-*.md`,
`s84g` -> `*-s84-*`, `r82` / `ref` -> `*-ref-*`; old numbers collided between people, so read the
match whose `summary:` fits. This file holds shared project facts only: no dates, no session index.

---

## Major Pivots
| What Changed | From | To | Ref |
|--------------|------|----|-----|
| Next design target | Tag mount | Servo scanner for the anchor on the car | s5 |
| Main idea | Office delivery robot | Restaurant waiter robot; "get" becomes "get / order" with an owner-set menu (see README, docs/robot-design.md) | 2026-11-26 |

---

## Architecture Decisions

### Active Decisions
| Decision | Ref |
|----------|-----|
| Anchor-first bring-up, tag later (tag now unblocked: power only) | s1, s4 |
| Heartbeat monitor POC as first software deliverable | s1 |
| Python + pyserial via uv for serial tooling | s1 |
| Do not replace the CP2102 on hardware-fault grounds: Windows loopback proved it works | s3 |
| Validate with Makerfabs Assistant before deeper custom parsing | s3 |
| Power the tag from ESP32 3.3V pin or an AMS1117-3.3 board, never a CH340 3.3V pin | ref |
| Anchor rides a servo scanner on the car front, patches facing forward, PCB centered on the axis | s5 |
| SG90 180 deg positional servo, swing +-90 deg (300 deg coverage with the 120 deg view) | s5 |
| Anchor slides in from the top; the plug in a side-wall window locks it in | s5 |
| Open-back head frame (clears the 5 mm shield + back connector) | s5 |
| Center hanger clip 10.5 mm behind the axis routes the cable; no cable hole | s5 |
| Low bracket with two M3 slots (54 mm apart, +-4 mm) bolts to the car plate | s5 |
| Cable strain relief: rib + U clip + zip-tie slot on the bracket back, ~25 mm slack loop to the head clip (chosen over the hollow axis for printing) | s6 |
| CAD as build123d scripts + boolean overlap checks + three.js viewer | s5 |
| One 5V >= 1 A supply for anchor, SG90 and ESP32 VIN; common ground | s5 |
| Lidar: Slamtec RPLIDAR C1 (ToF, 12 m, IP54), replacing the YDLIDAR X2; buying from AliExpress or DFRobot | 2026-11-27 |
| Table remote = one shield PCB on the Keyestudio ESP32 PLUS (KS5016, UNO headers): 2in TFT, joystick, 3 buttons, UWB tag power-only; firmware pins unchanged | shlomi.schwartz/2026-12-07-2102 |
| Shield PCB generated from code (`design.py` + `layout.py` -> KiCad files) and verified by `check_netlist.py` / `check_pcb.py`, never hand-edited in KiCad | shlomi.schwartz/2026-12-07-2102 |
| KS5016 header footprint is a project footprint: KiCad `Module:Arduino_UNO_R3` transposed (the real board is its mirror) | shlomi.schwartz/2026-12-07-2102 |
| PCB routing by our own stdlib Python router (`route_pcb.py`), not Freerouting or pcbnew (KiCad Python is blocked) | shlomi.schwartz/2026-12-07-2102 |

### Reversed/Abandoned Decisions
| Original Decision | Changed To | Ref |
|-------------------|------------|-----|
| v1 round 50 mm base, closed-pocket head, side cable | v2 low bracket + open frame (base too big for the car, cable would stretch) | s5 |
| Cable hole in the base | Center hanger clip that turns with the head | s5 |

---

## Known Issues & Technical Debt
- [ ] macOS + CP2102 ignores baud and replays a 63-byte pattern; treat macOS serial as unusable with this adapter. | s2
- [ ] Anchor on Windows `COM5` (CP2102) returns 0 bytes at all bauds; likely needs CH340-based setup first. | s3, ref
- [ ] Makerfabs Assistant v3.66 does not list `COM5`; retest with a CH340. | s3
- [ ] Scanner v2 uses assumed values: PCB 1.6 mm, 4-pin 1.25 mm plug, horn top 0.8 mm above spline, SG90 wire exit below 9 mm, stand-in car. | s5

### Deferred Decisions
- Ask Makerfabs to clarify CP2102 vs CH340 before buying a CH340, or just buy one (cheap). | s4

---

## Important Context

### Tag Dimensions (Gen2 Tag datasheet v1.0) | s4
- Outline 13 x 23 mm, 2 mm thick, 1.5 g.
- 16 castellated edge pads, 8 per long side, 1.27 mm pitch; pins 1-8 down left, 9-16 up right (top view, dot at pin 1).
- Pin 8/9 centers 2.0 mm from the pad end; rows span 2.0 to ~10.89 mm from that end; pins 1/16 ~12.1 mm from the antenna end.
- Antenna end (~11 mm) has no pads; keep it clear of metal. Shield covers the pad end.
- Not dimensioned: pad size (~1.0 x 1.4 mm by drawing), shield height, antenna footprint, PCB thickness.

### Tag Pins | ref
- 1 GND, 16 VCC 3.3V (200mA rated, ~12mA typical), 11 UART_TX, 12 UART_RX (115200), 13 reset (active low), 5 green LED, 6 red LED, 3/4 CLK/DIO, 2/7/8/9/10/14/15 NC (leave floating).

### Anchor | ref, s5
- 5V supply (not 3.3V), UART-TTL 115200. Front connector `VCC, GND, RXD, TXD` = red, black, yellow, green.
- Positioning frame: 81 bytes, 0x2A ... 0x23, XOR checksum at byte 79, little-endian; full layout in the ref entry.
- Board 39 x 30 mm, two copper patches on the front; T-shaped shield on the back, 5 mm total. | s5
- Cable connector is side-entry at the bottom corner of the back face (right edge seen from the front). | s5
- Two 2 mm holes at 9 and 30 mm, 2.2 mm up; AoA reads left/right along the 39 mm edge. | s5

### Gotchas & Pitfalls
- Identical bytes at every requested baud = adapter not applying baud. Run a throughput test (bytes/sec vs baud) before guessing rates. | s1
- Do not retry baud probing, DTR/RTS reset, or waveform reconstruction on the CP2102/macOS stream. | s1
- Do not power the tag from a CH340 3.3V pin (~25mA limit). | ref
- Never power the SG90 from a 3V3 pin; share ground between servo, anchor and ESP32. | s5
- Tighten the horn screw before sliding the anchor in: access is straight down the axis through the head. | s5
- Airlock (company app allowlist) kills KiCad's bundled Python (exit 137); do not try to bypass it. | shlomi.schwartz/2026-12-07-2102
- Start `kicad-cli` through `/bin/sh`; spawned directly from Python it gets SIGKILL. | shlomi.schwartz/2026-12-07-2102
- KiCad runs translocated (quarantined app): with the GUI closed, DRC reports `lib_footprint_issues`; ignore that check. | shlomi.schwartz/2026-12-07-2102
- Table remote rebuild order matters: schematic uuids change each rebuild, so regenerate the board after it; a board rebuild erases tracks. | shlomi.schwartz/2026-12-07-2102

### Things That Look Wrong But Aren't
- Binary protocol looks like garbage in a text terminal (~28% printable); judge health by 0x2A ... 0x23 framing. | s1
- The -X head rail has no back lip and the bottom back lip is split: the back connector must slide past. | s5
- The "plugged board lifted 1.5 mm hits head" fit check is meant to overlap (that is the lock). | s5

### External Dependencies & Constraints
- Makerfabs Assistant is Windows-only; a Windows PC is available. | s3
- Order #000027927: 2x tag, 1x anchor, 1x Makerfabs CP2102. One spare tag. | s4

---

## Where To Find Stuff
- `docs/`: official Gen2 Anchor and Tag datasheets (.docx; drawings are embedded images).
- `tools/MaUWB_AOA_Assistant/`: Makerfabs Windows assistant v3.66.
- `cad/anchor-scanner-v2/` (current): `build_parts.py` (all dimensions as constants), `verify_fit.py`, `index.html` viewer, `exports/` (print STLs + assembly STLs + fit_checks.json).
- `cad/anchor-scanner-v1/`: superseded round-base design, kept for reference.
- `cad/tag-mount-v3/`, `cad/elevator-base-v1/`, `cad/elevator-base-v2/`: older fixtures.
- `.claude/launch.json`: viewer servers `anchor-scanner-v2-viewer` (port 8766) and `anchor-scanner-viewer` (v1, 8765).
- Shared whiteboard: v1 sketches on top, V2 concept below (front, side, car top, clip top views).
- `ideas\nice to have`: project ideas list.
- `hardware/table-remote-pcb/`: table remote shield PCB (README has the parts, pins, measurements, rebuild command).
