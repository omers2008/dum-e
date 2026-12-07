---
summary: Tag datasheet dimensions (13x23x2, 1.27 pitch, pad rows 2.0-10.89 mm from pad end, antenna end clear), power-only wiring, order #000027927 (2 tags, Makerfabs CP2102), existing cad/tag-mount-v3, status migration.
legacy_ref: s4
---
#### 2026-10-04 (session 4, shlomi) - Tag datasheet dimensions, Makerfabs email reread, mount prep
- **Completed:** Read the Gen2 Tag datasheet (`docs/MaUWB_AOA Gen2 Tag_Data_Sheet_v1.0.docx`) including its 4 embedded images (product photo, pinout photo, schematic symbol, dimensioned footprint). Reread the Makerfabs support thread and the order confirmation in Gmail.
- **Tag dimensions (footprint drawing, scale cross-checked at ~40 px/mm on both 13 and 23 mm):**
  - Outline 13 x 23 mm, 2 mm thick, 1.5 g.
  - 16 castellated (half-hole edge) pads, 8 per long side, 1.27 mm pitch. Pins 1-8 run down the left side, 9-16 back up the right (9 bottom right, 16 top right). Dot marks pin 1 (top-left of the pad rows, top view).
  - Pins 8/9 centers are 2.0 mm from the bottom (pad) end. Rows span 2.0 to ~10.89 mm (2 + 7 x 1.27) from that end, so pins 1/16 are ~12.1 mm below the top end.
  - Top ~11 mm has no pads: ceramic antenna area (dark block in the photo). The metal shield covers the pad-end area.
  - NOT dimensioned: pad size (measures roughly 1.0 x 1.4 mm in the drawing), shield height, antenna footprint, PCB thickness. Measure with calipers before tight pockets.
- **Tag wiring conclusion:** the tag needs power only: 3.3V to pin 16, GND to pin 1. No UART or configuration needed (Makerfabs: "the AOA2TA do no need, so you can begin to use it with only power it on").
- **Order #000027927 (Aug 17, 2026):** 2x AOA2TA tag, 1x AOA2AN anchor, 1x Makerfabs `USB-UART Convertor- CP2102` (SKU MCI2102CP). So a spare tag exists, and the CP2102 came from Makerfabs itself, which contradicts the "CH340 required" reply. Offered to draft a follow-up asking Makerfabs to clarify; not sent.
- **Discoveries:** untracked `cad/tag-mount-v3/` already exists: two pogo-contact bench fixtures (side and top contact) in a public Onshape document, with STL print pack, `parameters.json`, `tag_mount.fs`. Its README assumes 0.8 mm PCB, 0.6 x 0.8 mm reference pads, 13.4 x 23.4 mm pocket, contact row 10.89 mm from non-antenna end, Ender-3 V3 SE PLA. Also untracked `cad/elevator-base-v1/`, `cad/elevator-base-v2/`, root `T8_all_parts_flat.stl`, `p.stl`. Origin of these is not recorded in status history.
- **Context:** User decided next session designs a 3D-printed tag mount.
- **Key changes:** Migrated `.ai-playground/project-status.md` to `.ai-playground/project-status/status.md` + `archive/`.
- **Tests:** none (no code changed).
