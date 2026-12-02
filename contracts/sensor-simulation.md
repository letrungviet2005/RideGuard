# Giao thức phòng mô phỏng cảm biến — v1

Phạm vi: Python desktop ↔ ESP32 qua USB Serial, **không phải UART HEX của LD2417**, không phải hợp đồng backend/BLE cấu hình. Firmware environment `sensor_simulation`; Serial 921600, 8N1, JSON UTF-8 một dòng kết thúc LF. BLE navigation giữ nguyên UUID và ACK ở [BLE protocol](ble-protocol.md).

## Envelope và giới hạn

Mỗi bản tin: `protocol_version:1`, `session_id` (1–40 ký tự chữ/số/`-`/`_`), `type`, `seq` (1..2147483647), `t_ms` (0..2147483647). Desktop dùng UUID hex 32 ký tự; session mới khi reset/đổi kịch bản. Sequence độc lập cho từng type và từng radar. IMU/radar yêu cầu sequence tăng và thời gian tăng trong stream, cho phép hai radar cùng timestamp. Không đưa nhãn kịch bản hoặc mức cảnh báo kỳ vọng vào firmware.

Giới hạn dòng 4096 byte kể LF, nesting ≤6, tối đa 4 targets/frame/radar; input buffer UART 8192 byte; mỗi lượt loop đọc tối đa 2048 byte. Giá trị numeric phải hữu hạn và nằm trong miền. Dòng lỗi phát ERROR và latch `INVALID_INPUT`; bắt đầu phiên mới để chạy lại. Không biến bản tin sai thành khung rỗng.

## Điều khiển

- `SESSION_START`: session khác phiên trước, có `rules` gồm `yaw_threshold_dps` (0.2–30), `confirm_ms` (50–2000), `hold_ms` (0–2000), `near_m` (1–100), `stale_ms` (100–2000). Xóa toàn bộ trạng thái cũ.
- `PAUSE`: giữ thời gian mô phỏng, kết quả `UNKNOWN/PAUSED`, không diễn giải pause thành an toàn.
- `RESUME`: chờ mẫu mới của cả IMU và hai radar; reset bộ lọc chuyển động.
- `SESSION_STOP`: dừng nhận mẫu của phiên, kết quả `NO_SESSION`.

Firmware trả `ACK` gồm envelope, `command`, `seq` echo lệnh. UI chỉ chuyển trạng thái khi ACK khớp session/command/seq; quá 3 giây đóng kết nối, không giả ACK. Chế độ offline ghi `OFFLINE`, không có xác nhận ESP32. `ERROR` thêm `reason_code`.

## IMU

`type:IMU`, `timestamp_ms` bằng `t_ms`; `ax_mps2,ay_mps2,az_mps2` trong ±200; `gx_dps,gy_dps,gz_dps` trong ±2000.

Thân xe X tiến/Y trái/Z lên. Mô hình phẳng không roll/pitch; `Rᵀ(a_world−g_world)`, trọng lực thế giới `(0,0,−9.80665)`. Đứng yên az=9.80665. Gyro nội bộ rad/s → degrees/s tại boundary. Yaw là đạo hàm heading, đổi dấu trong hai nửa chuyển làn; không suy ra rẽ từ vị trí làn. Không mô phỏng đầy đủ động lực học xe máy hoặc IMU gắn gương.

## Radar

`type:RADAR_FRAME`, `radar_id:LEFT|RIGHT`, `targets:[]` là khung hoạt động hợp lệ không có mục tiêu. Không có bản tin là thiếu dữ liệu, không phải khung rỗng.

Target có `track_id` 0..255, `dir` 1 trái/2 phải, `y_m` 0.001..150, `v_kmh` 0..655.35, `angle_deg` −80..80, `high_speed` 0/1, `associated` 0/1, `duration_frames` 0..255. Không xóa target chỉ vì associated=0. Key tracking: session + radar_id + track_id. Đây không phải định danh xe toàn cục.

Mô phỏng mount thân xe: LEFT `(0.65,+0.4)m`, RIGHT `(0.65,−0.4)m`, cả hai quay π rad về sau. Radar forward là Y, lateral là X hướng phải xe khi gắn mặc định. `lateral=y*tan(angle)`, `forward=y`; góc âm tương ứng trái trong mount này. Vị trí/góc mount là giả định phần mềm, chưa đo trên gương. Hình học cho phép cả hai radar cùng thấy một target; firmware xác định bên cảnh báo từ tọa độ target trong thân xe, không lấy tên radar thay cho bên target.

## Kết quả và luật thử nghiệm

`RESULT` 10 Hz có session/seq/t_ms, `paused`, `motion:LEFT|RIGHT|STRAIGHT|UNKNOWN`, `filtered_yaw_dps`, `heading_deg`, `sensors` (valid, sequence, timestamp, tuổi theo mô phỏng/thời gian thực), `targets`, `left/right` với level/reason/track_id/radar_id.

- `NONE / EMPTY_VALID_FRAMES`: cả hai radar và IMU fresh, không target bên đó.
- `MONITOR / TARGET_IN_ZONE`: có target hợp lệ trong vùng phát hiện.
- `HIGH / TURN_TOWARD_NEAR_TARGET`: target cùng bên nằm gần **và** xe đang thật sự nghiêng về bên đó. Cụ thể cần đồng thời: (a) yaw lọc vượt ngưỡng đủ thời gian và chỉ về phía target, (b) **góc lệch heading** (tích phân yaw) cũng cùng dấu với phía target. Mặc định 2°/s, 200 ms, 18 m; giữ tối đa 350 ms khi còn target.
- `UNKNOWN`: `NO_SESSION`, `PAUSED`, `INVALID_INPUT`, `LINK_STALE`, `IMU_STALE`, `RADAR_STALE`.

Điều kiện (b) là bắt buộc vì yaw **rate** đổi dấu giữa chuyển làn: nửa đầu xe rẽ trái (rate dương), nửa sau xe quay trả hưỡng về thẳng (rate âm) trong khi xe **vẫn đang nghiêng trái**. Chỉ dựa vào rate thì lúc quay trả hưỡng firmware sẽ tự nâng HIGH ở phía đối diện — cảnh báo sai cho một chiếc xe đang chỉ thẳng lại. Góc lệch heading giữ dấu suốt cả quỹ đạo nên phân biệt được "rẽ sang" với "quay về thẳng". `RESULT` có thêm `heading_deg` (độ) để đối chiếu.

Low-pass yaw τ=80 ms, confirm/hold theo thời gian mô phỏng. Freshness mặc định ≤260 ms theo mô phỏng và <1000 ms theo đồng hồ thực ESP32. Mất bất kỳ radar/IMU làm cả hai đèn UNKNOWN theo chính sách thận trọng. Desktop cũng bỏ màu cũ sau 1 giây không có RESULT đúng phiên hoặc ngay khi COM đóng. Unsigned speed trong giao thức Hi-Link **không được xem là tốc độ tiếp cận có dấu**; bộ luật hiện không ước lượng TTC, không phải thuật toán cảnh báo giao thông đã kiểm định.

## Nhịp và bằng chứng

Physics/IMU 100 Hz, radar cấu hình 65 ms mặc định (lấy mẫu tại tick physics kế tiếp, lượng tử ≤10 ms; thực tế luân phiên 60/70 ms), UI timer 16 ms. Radar chỉ phát khi đến lịch mới, không nhân số lần phát hiện theo FPS. Wall watchdog độc lập với thời gian mô phỏng. UI giới hạn catch-up; stall >250 ms yêu cầu PAUSE, không gửi dồn toàn bộ quá khứ.

Ngân sách 8N1 = baud/10 byte/s. Trước start kiểm tra bound `(100×330 + 2×1000/period_ms×(210+170×max_targets)) × playback_speed` ≤80% baud/10. Cấu hình vượt ngân sách phải giảm nhịp/số mục tiêu/tốc độ; không âm thầm drop samples. Queue TX 64/RX 256, overflow dừng phiên. Baud firmware cố định 921600; lựa chọn baud khác ở UI chỉ dành khi firmware được build tương ứng.

JSONL ghi `direction:TX|RX|OFFLINE|META`, wall_ns, message; META gồm seed/config/provenance và raw recording nếu replay. RX ghi đúng dữ liệu bo trả, không dùng để phát lại làm kết quả giả. `replay_session.py` chỉ gửi TX/OFFLINE sang bo trong session mới, lưu RX mới riêng.

## Thu dữ liệu thật — logger ngoài giao thức mô phỏng

Firmware `sensor_logger` là chương trình **riêng**, không thuộc giao thức
`RESULT` ở trên. Nó đọc LD2417 (UART1, 115200) và BMI160 (I2C 0x68),
đóng dấu mọi bản ghi bằng **cùng một bộ đếm `micros()` của ESP32**, rồi ghi
dòng văn bản ra USB serial 921600:

```
RADAR,<ms>,<frame>,<id>,<huong>,<y_m>,<v_kmh>,<goc>,<cao_toc>,<lien_ket>,<ton_tai>
IMU,<timestamp_us>,<ax_g>,<ay_g>,<az_g>,<gx_dps>,<gy_dps>,<gz_dps>,<temperature_C>
SCENARIO,<timestamp_us>,<start|end>
```

Cột `ms` của radar và cột `timestamp_us` của IMU dùng **chung một gốc**. Do
đó khi phát lại, **không được dời riêng từng file**: `replay.load` và
`imu_import.load` có tham số `rebase=False` để giữ nguyên đồng hồ gốc, và
desktop ghép hai luồng bằng `imu_offset_ms`. Nếu rebased độc lập, hai luồng
lệch nhau đúng bằng khoảng cách giữa mẫu đầu tiên của mỗi file.

Khung LD2417 theo **HLK-LD2417串口协议说明V1.0.4.pdf**: `AA AA | N | target×N | 55 55`,
mỗi target 10 byte little-endian (`id`, `dir` 1=trái/2=phải, `y_m`×100,
`v_kmh`×100, `state` bit0 tốc độ cao / bit1 liên kết / bit8-15 số frame,
`angle` int16 độ). Khung này **khác** LD2412/LD2410B (`F4 F3 F2 F1` + độ dài
+ `F8 F7 F6 F5`) và hai protocol không dùng chung decoder.

BMI160: chip ID `0x00` = `0xD1`, gyro `0x0C`, accelerometer `0x12`, nhiệt độ
`0x20`; `ACC_RANGE 0x41`=±2 g (16384 LSB/g), `GYR_RANGE 0x43`=±2000 °/s
(16.4 LSB/°/s), `ACC_CONF/GYR_CONF 0x28` = ODR 100 Hz, lệnh `0x7E`.

Logger **không** tự bịa khung cho radar phía còn thiếu và **không** tự quy
đổi RAW. Board một radar sẽ phát `RADAR_STALE` khi phát lại trong app mô
phỏng, vì app yêu cầu cả hai phía còn mới — đó là hành vi đúng.

Đối chiếu log đo với mô phỏng dùng `compare_capture.py`, chạy lại **đúng
state machine** của firmware (lọc yaw 80 ms, ngưỡng 2 dps, xác nhận 200 ms)
trên log IMU đo được.

## CSV IMU 14 cột — tầng PC (18/11/2026)

[Schema/profile và runbook](../tools/rideguard-simulator/IMU-CSV.md). Không đổi
giao thức JSON/luật ESP32. `user_table_v1` không định danh chip: hệ số RAW lấy
từ bảng người dùng, chưa xác minh phần cứng. Header chính xác:

```text
timestamp_us,ax_raw,ay_raw,az_raw,gx_raw,gy_raw,gz_raw,ax_g,ay_g,az_g,gx_dps,gy_dps,gz_dps,temperature_C
```

timestamp_us là integer µs tăng nghiêm ngặt; RAW int16, các giá trị còn lại
hữu hạn. Accel0,000122g/LSB; gyro0,0175°/s/LSB; profile kiểm RAW/unit với
dung sai5,1e-6 cho cột tham chiếu làm tròn. Metadata `<csv>.json` tách khỏi
14cột, có provenance/hash/profile/mount/seed/thời lượng. `USER_PROVIDED`
không tự thành dữ liệu đo có nhãn; `SYNTHETIC`/`SYNTHETIC_LIVE` là giả lập.

Lịch PC giữ µs và offsetµs; wire dùng ms=floor(t_us/1000), chỉ6giá trị vật lý
(accel×9,80665 sangm/s², gyrogiữdps) và envelope. Từ chối timestamp âm/trùngms
trướcSTART; không đẩy timestamp tương lai hoặc âm thầm bỏ mẫu. GridreplayPC5ms,
UI16ms, không cam kết realtimeµs. Không gửi RAW/temp để tăng tảiSerial.

TrầnSerial80% baud/10, estimateIMU330byte/mẫu cộng radar như trước. Với200Hz,
radar65ms/max4:1×bị từ chối,0,5×giữ đủmẫu. Không có resampling/drop/tăngbaud.
Phiên kết thúc khi cả radar và IMU EOF; không bịa thêm radar/IMU cho nguồn hết
sớm. Hai nguồn chỉ cùng thời lượng không chứng minh đồng bộ. UI luôn ghi nguồn
ghép chưa xác minh; EGO minh họa, đèn chỉ từ RESULT thực nhận.
