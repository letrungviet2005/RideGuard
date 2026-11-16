# BLE protocol — navigation demo v1 và thiết kế logical v0.2

## Navigation demo v1 — 17/11/2026

Đã có firmware `ble_navigation_demo` và Android client. Đây là wire format tối thiểu
cho nhận/giải mã/log/ACK chỉ đường, không triển khai envelope logical v0.2 phía dưới.
Không có một wire protocol navigation cũ cần giữ tương thích. Config/telemetry vẫn proposed.

- Service: `b7631000-4c6f-4a90-9f78-36ebfc170001`.
- RX: `b7631001-4c6f-4a90-9f78-36ebfc170001`, Write With Response.
- TX: `b7631002-4c6f-4a90-9f78-36ebfc170001`, Notify, CCCD 0x2902.
- Quảng bá service UUID; tên trong scan response `RideGuard-XXXX`, XXXX lấy từ MAC chip.
- ASCII, mỗi write là một frame đầy đủ, tối đa 20 byte (ATT MTU mặc định 23).
  Không newline, khoảng trắng, số âm, dấu cộng, số 0 đứng đầu, hoặc fragment/reassembly.
- Lệnh `N,<seq>,<maneuver>,<meters>`: seq 1–65535 tăng trong kết nối;
  maneuver L/R/S/X tương ứng LEFT/RIGHT/STRAIGHT/END; meters 0–99999; X bắt buộc 0.
  Ví dụ `N,42,L,50`, `N,43,R,120`, `N,44,S,300`, `N,45,X,0`.
- Thành công `A,<seq>` chỉ sau khi parse hợp lệ, cập nhật RAM và ghi `[NAV RX]`.
  Lỗi `E,<seq>,FMT` hoặc `E,<seq>,SEQ`; seq=0 nếu không xác định được sequence.
  Không ACK thành công cho gói lỗi. Gói >20 byte bị FMT/seq0.
- Sequence thấp hơn hoặc cùng sequence/khác payload bị SEQ. Duplicate cùng sequence/
  payload được ACK lại và làm mới thời điểm nhận. Không wrap sequence trong kết nối.
- Mỗi kết nối là một phiên mới, reset sequence. Chỉ một central; không tự kết nối theo tên.
  Android kiểm đúng service/RX/TX/CCCD; chỉ Ready sau CCCD write thành công.
- Một lệnh đang chờ tại một thời điểm, không queue/retry tự động. Deadline ACK 5 giây
  theo đồng hồ monotonic Android. Write callback không phải ACK; phải Notify khớp seq
  và write thành công. ACK cũ/sai seq/malformed bị bỏ qua; timeout ngắt GATT để tránh
  callback cũ nhập nhằng. App rời foreground/màn BLE sẽ ngắt và bỏ lệnh chờ.
- ESP32 giữ chỉ dẫn trong RAM, TTL cố định 10 giây tính từ receipt; END, hết TTL hoặc
  disconnect → unavailable. Disconnect quảng bá lại. Không GPS coordinates/history.
- Chưa pairing/encryption/authentication: chỉ demo trên bo do người dùng chủ động chọn,
  không xác minh ownership, không dùng để điều khiển phần cứng an toàn.
- ACK navigation **không phải config ACK**, không gọi backend config ACK/report.

Build/upload và bằng chứng thiết bị: [runbook demo](../docs/mobile/ble-navigation-demo.md).

## Logical v0.2 — thiết kế tương lai, chưa triển khai đầy đủ

Keep this contract separate from REST. Pairing/link security,
MTU, byte order, framing and bounded payload/retry limits need approval before firmware
writes. No ownership challenge/proof, OTA, trip history or raw cloud stream in MVP. BLE
pairing/link security is distinct from deferred backend possession proof. Internet/login
state never gates ESP32 radar + IMU → risk → HUD/vibration.

## Logical messages

Every envelope has protocol_version="0.2", message_id (UUID) and type. Wire encoding is
not finalized; JSON here is a logical model, not a claim that an envelope fits one packet.
Handshake exchanges compatible versions/capabilities and boot_id; unsupported versions
reject explicitly without applying partial settings. Receive/reassemble length limits and
timeouts are mandatory when implemented.

- Mobile → ESP32 navigation: cue (enum to approve), distance_m nullable nonnegative,
  ttl_ms positive bounded (maximum to approve), navigation_sequence and navigation_session_id.
  No GPS coordinate/history payload. TTL starts on ESP32 monotonic receipt; expired/disconnected
  navigation becomes unavailable, never SAFE. Sender must discard stale queued cues before send;
  local receive TTL alone cannot detect time already spent in the phone queue. Deduplicate/reject
  out-of-order sequence within session; new navigation session after reconnect.
- Mobile → ESP32 configuration: command_id, binding_id, schema_version=1, desired_version,
  full settings from [config schema](device-config.schema.json). Cùng binding không apply version thấp hơn
  version đang dùng; cùng version/cùng nội dung ACK lại; cùng version/khác nội dung lỗi.
  Binding mới thiết lập riêng, không so version giữa hai binding. Đây là hợp đồng, chưa có firmware code. Persisted
  binding-context reset on rebind and pairing authorization require approval; they are not
  cryptographic proof of ownership in this MVP.
- ESP32 → mobile config ACK: command_id, binding_id, reported_applied_version only after real
  apply. A rejection has an explicit reason/status and does not advance applied. Duplicate
  command returns prior result; old ACK cannot lower applied. Reconnect queries binding/applied
  before retry. Mobile REST ACK carries binding_id/reported_applied_version; server confirms
  issued version, but this remains a mobile assertion, not hardware attestation.
  Backend monotonic ACK không chứng minh firmware đã chống rollback.
- ESP32 → mobile diagnostics: firmware_version nullable, radar/imu/display/vibration status
  OK/ERROR/UNAVAILABLE/UNKNOWN, battery_percent integer 0–100 or null. Do not infer OK from BLE
  connected; unknown/unavailable/fault/stale internal radar samples do not map to OK. The
  normalized radar schema uses lower-case sample-quality states, distinct from report status.
- Optional ESP32 → mobile risk display: risk_state including UNKNOWN, scenario type and
  local observation age. Warning types/thresholds are not approved; app display cannot
  replace local HUD/rung or declare a missing signal SAFE.

Settings display_brightness 0–100/vibration_enabled are logical preferences, no guessed GPIO
or PWM. vibration_enabled=false tắt cơ cấu rung; HUD và xử lý nguy cơ vẫn hoạt động.
Không master-disable hoặc threshold AI. Low-brightness policy cần duyệt. Mobile cannot edit config offline; save backend first, BLE apply,
then REST ACK. No BLE → pending, not applied. See [flow](../docs/flows/configuration-sync.md).

## Clock ownership

ESP32 samples use boot_id + ESP32 monotonic_ms (wrap/reset handled explicitly); mobile queues
and RTT use phone monotonic clock. Navigation ttl_ms is a duration, not an absolute UTC
deadline. Diagnostics may include ESP32 age_ms/boot_id; mobile creates observed_at in its UTC
clock only for a fresh observation, never relabels stale cached telemetry. Server sets
received_at. Timestamp tolerance/order is [documented separately](../docs/flows/device-status-reporting.md).
Never subtract timestamps from phone/ESP32/server without a synchronization/error model to
claim latency. No radar pinout/protocol or ability to pass through mirror coating is assumed.
