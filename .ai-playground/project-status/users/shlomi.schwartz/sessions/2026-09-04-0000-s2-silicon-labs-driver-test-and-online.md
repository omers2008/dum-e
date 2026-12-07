---
summary: Silicon Labs v6.0.3 macOS driver: 63-byte replay at ~525 KB/s, impossible for UART; Makerfabs docs say any USB-TTL works; decision to cross-check on Windows.
legacy_ref: s2
---
#### 2026-09-04 (session 2, shlomi) - Silicon Labs driver test and online investigation
- **Completed:** Installed and approved the official Silicon Labs CP210x VCP macOS driver v6.0.3. Confirmed `com.silabs.cp210x` is activated and enabled; adapter appeared as both `/dev/cu.SLAB_USBtoUART` and `/dev/cu.usbserial-0001`. Retested both device nodes and researched Makerfabs GitHub, documentation, issues, Silicon Labs documentation, and relevant maker forum reports.
- **Key findings:**
  - Every requested baud (9600, 115200, 921600) delivered roughly 523-526 KB/s on both device nodes, with zero valid 81-byte `0x2A ... 0x23` frames and only seven byte values (`00/0c/70/7c/80/f0/fc`).
  - At 115200, the received data is an exact 63-byte pattern repeated indefinitely. A real 115200 8N1 UART can carry only about 11,520 B/s, so this stream cannot originate from the anchor UART. The 63-byte periodicity strongly suggests USB receive-packet/buffer replay.
  - The original built-in macOS path had already ignored baud settings at about 84,150 B/s. The Silicon Labs DriverKit driver made the symptom worse (~525 KB/s replay), so the third-party driver is not the original cause but may exacerbate it.
  - Makerfabs officially specifies TTL UART at 115200 and a generic USB-TTL adapter; CP2102 is not required. The GitHub Assistant is Windows-only. The only current Gen2 GitHub issue is unrelated parser logic; no Makerfabs/MakerHub community post documents this exact failure.
  - Forum reports only provide anecdotal support that cheap CP2102 adapters can be defective or unreliable; they do not establish the cause for this unit.
- **Context:** The driver installer initially failed Gatekeeper because the DMG inherited a WhatsApp/App Sandbox quarantine marker, then appeared to hang while waiting for Driver Extensions approval. After approval the extension activated normally.
- **Decision:** Test the same CP2102 + anchor wiring on Windows. If Windows also ignores baud or repeats/corrupts data, replace the adapter with a known-good FTDI, CH340, or genuine CP2102N. If Windows works, treat this as a macOS driver compatibility problem.
