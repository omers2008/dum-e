---
summary: Windows CP210x driver install (COM5), 0 bytes from anchor at all bauds, loopback passes, wiring colors validated, Makerfabs Assistant shows empty port list.
legacy_ref: s3
---
#### 2026-09-04 (session 3, shlomi) - Windows CP2102 driver, loopback, wiring validation, and Makerfabs Assistant
- **Completed:** Connected the CP2102 adapter to the user's Windows PC. Installed the official Silicon Labs CP210x Universal Windows Driver from Silicon Labs after Windows initially showed the adapter as `CP2102 USB to UART Bridge Controller` with Code 28 / driver not installed. After elevated `pnputil` install, Windows recognized it as `Silicon Labs CP210x USB to UART Bridge (COM5)`.
- **Completed:** Ran raw serial tests on `COM5`. With the anchor attached, reads returned 0 bytes at 9600, 38400, 57600, 115200, 230400, 460800, and 921600.
- **Completed:** Ran a CP2102 loopback test with TXD connected directly to RXD. Sent `DUME_LOOPBACK_12345` at 115200 and received the exact same 19 bytes back, proving the adapter and Windows driver path can transmit/receive normally.
- **Completed:** Validated wiring from user photos:
  - Anchor front-side UART connector labels are `VCC, GND, RXD, TXD`; observed colors were red, black, yellow, green respectively.
  - Correct CP2102 mapping is red -> `5V`, black -> `GND`, green(anchor TXD) -> adapter `RXD`, yellow(anchor RXD) -> adapter `TXD`.
  - The back-side `VCC / CLK / DIO / GND` label appears to describe a different debug/programming-style interface, not the UART mapping to use for serial.
- **Completed:** Downloaded and extracted `MaUWB_AOA_Assistant.zip` from the official Makerfabs `MaUWB_AOA-Gen2` GitHub repository into `tools/MaUWB_AOA_Assistant/`. Launched `MaUWB_Assistant(v3.66).exe`.
- **Completed:** Used Computer Use to navigate Makerfabs Assistant. Selected `UWB Product -> AOA Series -> Dev Board`, which opened the main AOA form (`Makerfabs[AOA系列v3.6.6]`). The top-right serial dropdown and the separate serial/network helper both showed an empty port field. The helper's scan/magnifying-glass button closed the helper but did not populate the main port dropdown. Restarting the app and reselecting the dev board did not change this.
- **Key finding:** Windows still reports `Silicon Labs CP210x USB to UART Bridge (COM5)` as present and OK, but Makerfabs Assistant does not enumerate it. Next best test is to run Makerfabs Assistant as administrator and check whether `COM5` appears. If not, investigate whether the assistant has an old Qt serial-port enumeration issue with the current CP210x Universal Windows Driver.
- **Current interpretation:** The CP2102 is not faulty. The anchor is powered/flashing, but raw serial is silent. Next diagnosis should focus on vendor tool configuration, whether the selected connector/mode is the telemetry UART, whether a tag must be powered/paired, or whether firmware/config differs from the datasheet expectation that frames stream continuously.
