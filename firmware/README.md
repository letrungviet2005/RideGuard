# RideGuard firmware

PlatformIO Core 6.1.18, espressif32 6.12.0 / Arduino ESP32 2.0.17, board `nodemcu-32s`.
Create a firmware-only Python environment, install requirements.txt, then:

```sh
python -m platformio run -e ld2451
python -m platformio run -e ld2417
python -m platformio device monitor --baud 115200
```

Run in firmware/ using its environment. Both environments compile, but each binary includes
exactly one radar decoder. Default is ld2451 for compilation only, not a hardware selection.
Hai environment radar vẫn là foundation. Demo chỉ đường có environment riêng `ble_navigation_demo`; xem trạng thái upload trong runbook bên dưới.

USB serial startup log only; peripheral pins are unassigned and motor/radar/TFT are never
activated. Decoders explicitly return NotImplemented and reset output to unavailable/null;
no fake SAFE or fabricated data. Radar metadata keeps sensor, unit-suffixed fields,
distance definition, availability and monotonic receipt time. Target IDs are unverified hints.
**Proposed MVP:** radar + IMU joint temporal processing per target, local HUD/rung; Internet,
REST account expiry and server registry status must not disable core warnings. BLE carries
navigation cue/distance/TTL, binding-scoped config/version, ACK and hardware status metadata,
not trips or possession challenge. [BLE contract](../contracts/ble-protocol.md) is logical
có navigation demo v1; logical v0.2/config/diagnostics vẫn proposed. Pending config is not applied; battery remains null until
measurement hardware is verified. Hợp đồng mới: vibration_enabled=false tắt cơ cấu rung, HUD/risk vẫn chạy.
Cùng binding không apply version thấp hơn; cùng version/cùng nội dung ACK lại; cùng version/khác
nội dung lỗi. Binding mới có thiết lập riêng, không so version giữa binding. Chưa triển khai
firmware anti-rollback; backend ACK monotonic không chứng minh phần cứng đã làm việc này.
Direction-change versus straight-line rear-approach policies need approval; IMU cannot
know turn intent and same-side motion alone is insufficient. See [AI design](../ai/README.md).
See [architecture](../docs/architecture/system-overview.md) for planned modules (IMU/display/
vibration/tracking/features/risk/navigation/communication/UI/power/diagnostics).

Windows paths with spaces/parentheses can break PlatformIO postinstall scripts. Use an
unused drive mapping to the SAME workspace, e.g. `subst R: "<repository absolute path>"`,
then `R:\firmware\.venv\Scripts\python.exe -m platformio run -d R:\firmware -e ld2451 -e ld2417`.
Remove mapping with `subst R: /D` when done. Do not replace an occupied drive. If interrupted
esptool postinstall left missing intelhex, installing this project's pinned requirements
provides the required dependency. No hardware function is verified by compilation.

## Navigation BLE demo — 17/11/2026

Environment `ble_navigation_demo` chỉ build `src/ble_navigation_demo.cpp`, không thay source radar. RX Write With Response, TX Notify; parser/giới hạn nằm trong `include/navigation_wire.hpp`. Không điều khiển peripheral GPIO. [Runbook, APK và bằng chứng thiết bị](../docs/mobile/ble-navigation-demo.md).
