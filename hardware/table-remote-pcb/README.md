# Table remote PCB (v1)

One board for the DUM-E table remote: the Pocket Arcade (ESP32, 2" screen, joystick, 3 buttons)
plus the UWB Gen2 tag, with no breadboard and no jumper wires.

The board is a **shield**: it sits on top of the Keyestudio ESP32 PLUS (KS5016, an ESP32 board in
the Arduino UNO shape), and its male pin headers plug into the KS5016's UNO headers.

- **Power:** the KS5016's own USB-C port, from a phone charger. Nothing else on the board makes power.
- **Tag:** power only (pin 1 GND, pin 16 3.3 V). Its serial pins stay unconnected.
- **Firmware:** unchanged. Every pin matches the current Pocket Arcade wiring.

## Files

| File | What it is |
|---|---|
| `design.py` | Parts and connections: the one place to change a pin |
| `measurements.json` | Caliper sizes of the real parts (raw values from `measure.html`) |
| `measure.html` | The 3D measuring page (published as an artifact) |
| `layout.py` | Part placement on the shield, a clearance check, and `floorplan.svg` (1:1, print it) |
| `floorplan.pdf` | The same floorplan as an A4 landscape page, for printing at 100% |
| `gen_schematic.py` | Writes the KiCad project from `design.py` |
| `check_netlist.py` | Exports KiCad's netlist and checks every connection against `design.py` |
| `table-remote.kicad_pro` / `.kicad_sch` | The KiCad project (generated, open it in KiCad) |
| `table_remote.kicad_sym` | Project symbols: KS5016 ESP32 board and the Gen2 tag |
| `gen_pcb.py` | Writes `table-remote.kicad_pcb` (parts placed from `layout.py`, nets from the netlist), `table_remote.pretty` and `fp-lib-table` |
| `route_pcb.py` | Routes every track (grid A* on both layers, standard library only) and has KiCad pour the bottom-layer ground fill |
| `check_pcb.py` | DRC with schematic parity (all connections routed), every drill hit against `layout.py` and the vias, every pad's net and pin position, then the 1:1 print `exports/table-remote-pcb-1to1.pdf` |
| `export_fab.py` | Order files: Gerbers and drill files (plated and unplated apart) in `exports/table-remote-fab.zip` |
| `exports/` | Schematic as PDF, PNG and SVG; KiCad netlist, ERC and DRC reports, drill file, 1:1 board print |

Rebuild after changing `design.py` or `layout.py` (in this order: the board links to the
schematic's symbol ids, which change on every schematic rebuild). Close KiCad first.

```bash
uv run --python 3.12 gen_schematic.py && uv run --python 3.12 check_netlist.py && uv run --python 3.12 gen_pcb.py && uv run --python 3.12 route_pcb.py && uv run --python 3.12 check_pcb.py && uv run --python 3.12 export_fab.py
```

Tracks come from `route_pcb.py`: rebuilding overwrites any track drawn by hand in KiCad. `gen_schematic.py` also rewrites
`table-remote.kicad_pro`, so design rules set in KiCad are lost on a schematic rebuild.

## Parts and what gets soldered

| Ref | Part | How it mounts | Solder joints |
|---|---|---|---|
| U1 | Keyestudio ESP32 PLUS (KS5016) | Male UNO shield headers (8+6+10+8) plug into the KS5016 | 32 |
| J1 | 2" ST7789 TFT (GMT020-02-8P) | One 1x8 female header; the screen plugs in | 8 |
| J2 | Joystick module | Its right-angle header swapped for a straight 1x5 male header, soldered through the shield | 5 |
| SW1-SW3 | 12x12 mm push buttons (BACK, SELECT, ALT) | Through-hole, 4 legs each | 12 |
| U2 | MaUWB_AOA Gen2 tag | Edge pads: 2 power + 2 holding pads | 4 |
| C1 | 10 uF electrolytic, next to the tag | Through-hole | 2 |
| C2 | 100 nF ceramic, next to the tag | Through-hole | 2 |
| H1-H11 | Screw holes: 2 KS5016, 4 screen (M2), 2 joystick, 3 case | Nothing to solder | 0 |
| | **Total** | | **65** |

All joints except the tag are through-hole at 2.54 mm. The tag is the only fine-pitch part.

## Connections

| Signal | ESP32 (UNO header label) | Goes to |
|---|---|---|
| 3.3 V | 3V3 | TFT VCC and BL, joystick V, tag pin 16, C1, C2 |
| GND | GND | TFT GND, joystick G, all buttons, tag pin 1, C1, C2 |
| TFT clock | GPIO18 (D13) | TFT SCL |
| TFT data | GPIO23 (D11) | TFT SDA |
| TFT reset | GPIO25 (D3) | TFT RST |
| TFT data/command | GPIO26 (D2) | TFT DC |
| TFT chip select | GPIO27 (D6) | TFT CS |
| Joystick X | GPIO34 (A2) | Joystick X |
| Joystick Y | GPIO35 (A3) | Joystick Y |
| Back button | GPIO12 (D8) | SW1 to GND (no pull-up: boot pin) |
| Select button | GPIO13 (D9) | SW2 to GND |
| Alt button | GPIO14 (D7) | SW3 to GND |

## Measured parts

Measured with calipers on the real parts (2026-12-07), plus the tag datasheet in `docs/`.

| Part | What we know |
|---|---|
| KS5016 | 68.6 x 53.59 mm, UNO outline. Holes 3.2 mm, 27.94 mm between centres (UNO pattern). Yellow female headers 8.5 mm tall, G/V/S pin rows 7.81 mm, DC jack 10.92 mm. USB-C: its near side is 36 mm from the corner by the DC jack. About 2 mm sticks out under the board. |
| Screen GMT020-02-8P (VER 1.21) | Board 62.04 x 37.28 x 1.2 mm. Pins GND, VCC, SCL, SDA, RST, DC, CS, BL; pin 1 (square pad) is GND, 9.5 mm from the long edge. Pin row 2.8 mm from the short edge, pins out the back: plastic 2.45 mm, tips 7.49 mm from the back. Holes 2.5 mm, centres 58 x 27.83 mm apart (the 27.83 checked with calipers; the drawing says 28), 2.0 mm from the short edges and 4.5 mm from the long edge. Glass 51.2 x 35.7 x 2.2 mm, starting 3.42 mm from the pin row. |
| Joystick module | Board 48.25 x 23.79 x 1.6 mm. Pins G, V, B, X, Y on a right-angle header; solder joints 7.8 mm from the pin edge, Seen from the top with the pins at the back, left to right: Y, X, B, V, G; the header is centred: its yellow plastic is 5.61 mm from the left edge and 5.54 mm from the right, so the header is centred and Y and G sit (23.8 - 10.16) / 2 = 6.82 mm from their edges. Keyestudio's KS5020 manual gives the module as 47.6 x 23.8 x 34.5 mm with 2.54 mm pitch, and the sibling KS6082 drawing shows 4.8 mm holes 16 mm apart with a centred header (both checked 2026-12-07). The pin row and hole positions along the board (7.8 and 13.14 mm from the pin edge) are caliper only; 48.25 mm is kept as the outline length (the manual says 47.6) because a larger keep-out is the safe side. Accuracy needed is modest: the M3 screws have about 0.9 mm of play in the 4.8 mm holes, so solder the header to the module and the shield in one go, with the module screwed down, and the pins line up. Holes 4.8 mm, centres 16.0 mm apart (Lego pitch per the seller's page; caliper 15.84), 13.14 mm from the pin edge, 3.85 mm from the long edges. Stick centre about 35.4 mm from the pin edge. Lower dome 25.76 mm wide, its rim 11.3 mm above the board; top pad 19.54 mm wide; total height 28.4 mm. 2.61 mm sticks out under the board. |
| Buttons | 12 x 12 mm tactile switch (11.92 mm body, 3.12 mm tall), 4 legs 1.0 mm wide and 2.58 mm long. Gap between legs 4.11 mm, so 5.0 mm centre to centre: KiCad `SW_PUSH-12mm` (pads 12.5 x 5.0 mm). 12.3 mm tall with the cap; cap 11.45 mm, its flange 12.95 mm. |
| UWB tag | 13 x 23 x 2 mm. Two rows of 8 edge pads (castellated), 1.27 mm pitch. Lowest pad centre 2 mm from the non-antenna end, top pad (pins 1 and 16) 10.89 mm. Pin 1 GND and pin 16 VCC sit at the antenna side of the rows. Antenna end (about 12 mm) gets no copper under it. |

All raw values are in `measurements.json`. Edge values were measured to the near side of a hole;
the centres above add half the hole diameter.

## Tolerances (calipers are not exact)

Every size above came from a hand caliper, so the layout leaves room for error:

- **Positions:** treat each measured position as +-0.5 mm, and +-1 mm for the ones marked
  approximate in `measurements.json` (stick centre, joystick G pin, KS5016 underside).
- **Mounting holes:** drill 0.4 mm larger than the measured hole and the screw (for example
  2.9 mm for the screen's M2 holes), so a small offset still lines up.
- **Part outlines:** keep at least 1 mm between neighbouring part outlines, and 1.5 mm around
  the joystick dome and the button caps.
- **Pin headers:** the 2.54 mm pitch is exact; only the header's position carries the error.
  A female header lets the part shift a little; screws through oversized holes take the rest.
- **Heights:** keep at least 1 mm air under the shield above any part on the KS5016.

## Height check under the shield

The shield's male headers sit on the 8.5 mm yellow headers, and their 2.5 mm plastic adds the
rest: the shield's underside is about 11.0 mm above the KS5016.

- **G/V/S pin rows (7.81 mm):** about 3.2 mm of air. Shield leads trimmed to 1.5 mm are fine.
- **DC jack (10.92 mm):** only about 0.1 mm of air, less than the tolerance. Decided: the shield
  has a notch above the jack, 1.5 mm wider than the jack on every side. The jack's side-to-side
  position is measured on the KS5016 (6.97 mm from the power-header edge, 36.25 mm from the
  digital edge); the v2 print showed the UNO footprint's jack position was off by about 4 mm.
  Its depth from the back edge still comes from the UNO footprint. The KS5016 hole next to the
  jack is not used: an M3 head there would sit on the notch corner. Nor is the one by pin 32
  (SCL): the KS5016's female header ends 2.29 mm from its centre, so no standoff fits.

## Floorplan v3 (`layout.py`, `floorplan.svg`)

Shield 137 x 72 mm, back edge (KS5016 USB-C) at the top. Seen from above, the KS5016's DC jack
and power/analog header are on the left, USB-C and the digital header on the right (checked by
laying the real board next to the v1 print; v1 had it mirrored). Left to right:

- **Joystick (J2):** left side, pin edge facing the back, dome towards the user. Mounted low:
  straight pins soldered through the shield, the module on 4 mm spacers, M3 screws through its
  two holes into case posts. Its pins and dome positions come from the measurements.
- **Screen (J1):** centre, over the KS5016, pins on the right (short traces to the digital
  header). Plugs into an 8.5 mm female header; four M2 standoffs about 11 mm tall.
- **Buttons:** right side, on a diagonal (BACK front-left, SELECT, ALT back-right), 19 mm apart.
- **Tag (U2):** back-right corner, antenna end over a corner notch (no board and no copper
  under it), at least 8 mm from any part. C1 and C2 sit just left of it, outside that zone.
- **Holes:** 2 at the KS5016's UNO holes (front edge; the headers hold the back), 2 for the joystick screws, 3 for case posts (one
  under the button area, which overhangs the KS5016).

`layout.py` checks every pair of parts that share a height band and fails on less than 1 mm
(1.5 mm around the dome and button caps, 8 mm around the tag antenna).

**Careful in KiCad:** the real KS5016 is the mirror image of KiCad's
`Module:Arduino_UNO_R3` footprint as drawn. The PCB needs that footprint flipped (or our own
footprint), checked against the print, or the shield will not plug in.

Open questions before routing:

- [x] Joystick: the right-angle header (yellow plastic) is replaced by a straight 1x5 header.
  Snip each pin just past the bend, pull the 5 stubs out one by one while heating the joint
  underneath, clear the holes, then fit the straight header from below (plastic under the
  module, long pins down) and solder on top.
- [x] Joystick underside: only 3 small SMD resistors and the solder joints (seller's photo,
  2.61 mm measured), so the 4 mm spacers leave about 1.4 mm of air.
- [x] Joystick axes and screen rotation: not a board question. The firmware fixes them
  (`ROTATION` 1/3, swap or invert X and Y). The joystick silkscreen shows X pointing to the pins
  (back) and Y to the left.
- [x] Print `floorplan.svg` at 100% and lay the real parts on it: KS5016 header holes and the
  DC jack inside its notch both fit on the v3 print (2026-12-07). Screen GND is at the back end of its
  header (square pad, read off the module's back, 2026-12-07). Joystick G is on the right, next to the screen
  (checked on the module, 2026-12-07).

Before ordering: print the finished layout at 100% scale on paper and lay the real parts on it.

## Board v1 (`gen_pcb.py` placed, `route_pcb.py` routed)

Every part sits where `layout.py` puts it; `check_pcb.py` proves it from KiCad's own drill file
(72 holes and pins) and pad list (38 nets, 47 pin positions). The KS5016 header is a project
footprint: KiCad's UNO pads transposed, because the real board is that footprint's mirror.

Paper check of `exports/table-remote-pcb-1to1.pdf` (print at 100%, the board is 137 mm wide):

- [ ] KS5016 pins match the printed names (IO0 at the back of the left row, RXD0 at the front of the right row).
- [ ] Screen pins: GND at the back; joystick pins Y X B V G left to right.
- [ ] Buttons, caps and every hole land on the parts.
- [x] Tag: pin 1 (GND) top-left with the antenna at the back, checked on the physical tag. The
  datasheet drawing does not say which face it shows; a swap reverses the tag's supply.
  Checked 2026-12-07: the top-left pad beeps to the metal shield can (ground).

Open before ordering:

- [x] **KS hole by pin 32 (SCL):** dropped 2026-12-07. The KS5016's female header ends 2.29 mm
  from its centre, so a standard M3 standoff does not fit, and the head touched pad 32.
- [x] **Button legs, multimeter, 2026-12-07:** the legs 12.5 mm apart are always joined (each
  pair is one footprint pad number); legs 5 mm apart, or diagonal, close only when pressed. This
  matches `SW_PUSH-12mm`, so the board's copper link between the far legs is right.
- [x] **Tag underside at the pad 16 via, photo, 2026-12-07:** solder mask there (green), no bare
  copper; the tag's own edge pads reach about 0.7 mm in, the via ring starts 1.2 mm in.
- [x] **Route the tracks:** done 2026-12-07 by `route_pcb.py`, DRC clean with 0 unconnected.
  Colour view of both layers: `exports/table-remote-routed.pdf`.

Routing rules (`route_pcb.py`, all stricter than KiCad's defaults):

- Signal tracks 0.3 mm, `+3V3` and `GND` 0.5 mm; vias 0.8 mm with a 0.4 mm drill.
- 0.3 mm between copper of different nets, 0.6 mm to the board edge.
- No copper in the rule areas `gen_pcb.py` draws: the tag antenna and 8 mm around it, the ESP32
  antenna below the shield, under every screw head, standoff and spacer, and on top copper under
  the tag body (its unused castellations sit there).
- Tag pad 16 (3V3) is boxed in by the antenna area, the board edge and the tag body, so it gets
  a fixed short stub to a tented via under the tag, then continues on the bottom layer.
- Tracks prefer the top layer, so the ground fill on the bottom stays mostly whole.

## Ordering the board

Upload `exports/table-remote-fab.zip` (made by `export_fab.py`; 7 Gerber layers, PTH and NPTH
drill files, Gerber job file) to any 2-layer board house. Order settings:

- 2 layers, FR-4, 1.6 mm thick, 1 oz copper, 137 x 72 mm (the house reads it from the outline).
- Any solder mask colour, white silkscreen, HASL finish (lead-free if offered).
- Minimum quantity (usually 5). No assembly, no stencil: every part is soldered by hand.

### Order placed (board v1)

- **Maker:** JLCPCB, ordered and paid 2026-12-07.
- **Order:** W2026120804041993, PCB item Y2-14348930A (`table-remote-fab_Y2`).
- **Settings:** 5 pcs (JLCPCB minimum; 2 needed), 2 layers, FR4 TG135, 1.6 mm, green mask,
  white silkscreen, lead-free HASL, 1 oz, tented vias, 2-day build.
- **Shipping:** FedEx Express to Israel, quoted 6-9 business days after the build.
- **Paid:** $27.32 total ($10.27 boards + $17.05 shipping, after a coupon).
- **Status on 2026-12-07:** paid, file review in progress (10-60 min in business hours).
  Track it at https://jlcpcb.com/user-center/orders/.

## Must check before the board layout

These do not change the schematic, only the footprints:

- [x] **ESP32 board:** Keyestudio KS5016, UNO headers. Pin map read from its schematic (JM1-JM4).
  Careful: on this board the UNO IOREF and AREF positions carry 5V; the shield leaves them unused.
- [x] **Board size:** screen, joystick, 3 buttons and tag will not all fit in the 68.6 x 53.3 mm UNO
  outline, so the shield will be larger than the KS5016 and overhang it.
- [x] **TFT header order:** GND, VCC, SCL, SDA, RST, DC, CS, BL, read off the module.
- [x] **Joystick header order:** Y, X, B, V, G left to right from the top, pins at the back.
  Footprint pin 1 is Y, on the left (red on the floorplan), matching design.py.
- [x] **Tag footprint:** pad positions from the datasheet drawing (see Measured parts); antenna
  end kept clear of copper: the notch is 10.5 mm deep (the power pads start at 12.11), and the
  last 1.5 mm of antenna over the board is a copper keep-out.
