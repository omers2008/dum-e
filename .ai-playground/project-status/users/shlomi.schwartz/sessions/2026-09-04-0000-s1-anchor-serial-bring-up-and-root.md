---
summary: Anchor detected via CP2102 on macOS; throughput test shows baud ignored (84,150 B/s at any baud); failed decode attempts not to retry.
legacy_ref: s1
---
#### 2026-09-04 (session 1, shlomi) - Anchor serial bring-up and root-cause of garbled data
- **Completed:** Detected anchor on /dev/cu.usbserial-0001 (CP2102, Silicon Labs VID 0x10C4 / PID 0xEA60). Diagnosed why all serial reads are garbage. Pulled and read the official Gen2 anchor datasheet.
- **Key findings:**
  - The CP2102 adapter or its macOS driver path ignores baud-rate commands under the built-in macOS driver. It delivered exactly 84,150 bytes/sec regardless of requested baud (9600 through 3M), shredding the anchor's 115200 stream into artifacts (byte alphabet limited to 00/0c/70/7c/80/f0/fc). Later testing showed hardware failure/counterfeit hardware is likely but not yet proven; use the Windows cross-check to distinguish it from macOS incompatibility.
  - Tried and failed: baud probing (9600-3M), DTR/RTS reset pulse, waveform reconstruction + brute-force timing-ratio decode (units 1.5-17, both polarities). All produced artifacts, no real frames. Do not retry these; the data loss happens inside the chip.
- **Context:** User plugged the anchor in via external CP2102 USB-TTL dongle.
- **Next action agreed:** Install Silicon Labs CP210x VCP Mac driver v6.0.3, replug, and retest. This was completed and failed; see the newer session entry.
