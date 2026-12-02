# Thu đồng bộ radar LD2417 + IMU BMI160 — RideGuard Sensor Lab — 18/11/2026

Phạm vi: firmware logger mới (`firmware/src/sensor_logger.cpp`,
`firmware/src/drivers/ld2417_protocol.cpp`, `firmware/src/drivers/bmi160.cpp`) và
bộ công cụ máy tính (`tools/rideguard-simulator/capture_hardware.py`,
`compare_capture.py`, `make_synthetic_capture.py`). Đã đọc mã hiện tại, giữ các
thay đổi sẵn có trong workspace, không sửa hợp đồng giao thức của app mô phỏng,
không đụng demo BLE điều hướng.

## Vấn đề cần giải

Yêu cầu gốc: *thu đồng bộ radar + IMU thật, có log đi thẳng, rẽ trái/phải và
rung đường để đối chiếu với mô phỏng.*

Ràng buộc phát hiện khi khảo sát:

| Ràng buộc | Hệ quả |
|---|---|
| Board chỉ có **1** LD2417 + **1** BMI160 | App mô phỏng yêu cầu **cả hai** phía radar còn mới → log một radar sẽ luôn cho `RADAR_STALE`. Đây là hành vi đúng, không phải lỗi. |
| Hai log rời rạc đến từ hai đồng hồ khác nhau | Phải canh thủ công, sai số tích luỹ theo thời gian. |
| Board CP210x **không** tự reset được qua RTS/DTR | `esptool` báo `Wrong boot mode (0x13)` → phải giữ nút BOOT thủ công. |
| `micros()` là bộ đếm 32 bit | Rollover sau ~71.6 phút → timestamp vỡ nếu ghi lâu. |

## Thay đổi

### Firmware — environment `sensor_logger` (mới)

- **`firmware/src/sensor_logger.cpp`**: đọc LD2417 trên **UART2** (GPIO17 = RX2
  nhận TXC của radar, GPIO16 = TX2) ở 115200, và BMI160 trên **I2C** (GPIO21/
  GPIO22, địa chỉ 0x68) ở 100 Hz. Ghi ra USB serial 921600 dạng dòng văn bản:
  `RADAR,…`, `IMU,…`, `SCENARIO,…`.
  - **Mọi bản ghi đóng dấu bằng cùng một bộ đếm `micros()`** → log radar và
    log IMU là một timeline, không cần hiệu chỉnh đồng hồ PC với đồng hồ ESP32.
  - Gốc thời gian đặt **cố định trong `setup()`**, trước khi đọc cảm biến nào,
    nên không phụ thuộc cảm biến nào phát bản ghi trước.
  - Mỗi target của một khung radar dùng **cùng một timestamp**. Lấy đồng hồ riêng
    cho từng target làm các dòng cùng khung lệch nhau vài µs, và parser desktop
    từ chối radar stream có timestamp giảm.
  - Đếm **rollover** của `micros()` để phiên ghi dài không làm vỡ timestamp.
  - Lệnh từ host: `s` / `e` đánh dấu kịch bản, `x` in thống kê.
- **`firmware/src/drivers/ld2417_protocol.cpp`** + `include/ld2417_protocol.hpp`:
  decoder byte cho byte theo **HLK-LD2417串口协议说明V1.0.4.pdf** — khung
  `AA AA | N | target×N | 55 55`, mỗi target 10 byte little-endian. Khung này
  **khác** LD2412/LD2410B (`F4 F3 F2 F1` + độ dài + `F8 F7 F6 F5`).
  Có resync khi gặp byte rác, và từ chối giá trị ngoài miền protocol.
- **`firmware/src/drivers/bmi160.cpp`** + `include/bmi160.hpp`: probe chip ID
  (`0x00` = `0xD1`), soft reset, bật accel/gyro normal mode, đặt range
  (±2 g, ±2000 °/s) và ODR 100 Hz **trước khi** bật normal mode, rồi đọc gyro
  `0x0C`, accelerometer `0x12`, nhiệt độ `0x20`. Scale theo datasheet:
  16384 LSB/g và 16.4 LSB/(°/s).
- **`firmware/platformio.ini`**: thêm `[env:sensor_logger]`, và loại trừ file
  mới khỏi `build_src_filter` của các env cũ.

### Máy tính

- **`capture_hardware.py`** (mới): đọc log từ COM, tách thành
  `radar_<kịch bản>.csv` (định dạng Hi-Link) + `imu_<kịch bản>.csv`
  (schema BMI160), **giữ nguyên đồng hồ gốc** của cả hai file. Có `--from-file`
  để xử lý lại log đã ghi. `validate()` báo trước các lỗi mà parser của app sẽ
  từ chối (id trùng trong một khung, >4 target, timestamp giảm).
- **`compare_capture.py`** (mới): đối chiếu bản ghi với mô phỏng. Đo nhịp ghi,
  yaw lọc, gyro thô, và **mô phỏng lại đúng state machine của firmware** (lọc
  yaw 80 ms, ngưỡng 2 dps, xác nhận 200 ms) trên log IMU đo được, để trả lời
  "firmware có tin là xe đang rẽ không?" bằng chính dữ liệu thật.
- **`make_synthetic_capture.py`** (mới): bộ dữ liệu **giả lập** đúng định dạng
  firmware, để kiểm thử toàn bộ pipeline khi chưa có board.
- **`rideguard_sim/replay.py`**: `load(..., rebase=False)` giữ nguyên `ms` gốc.
- **`rideguard_sim/imu_import.py`**: `load(..., rebase=False)` giữ nguyên
  `timestamp_us` gốc.
- **`rideguard_sim/session.py`**: `load_replay()` và `load_imu(..., rebase=)`.
- **`rideguard_sim/ui.py`**: checkbox **"Log đồng bộ (radar + IMU cùng đồng hồ)"**
  và nhãn provenance hiện rõ `ĐỒNG BỘ CÙNG ĐỒNG HỒ` / `HAI ĐỒNG HỒ RIÊNG`.

### Vì sao cần `rebase=False`

`replay.load` và `imu_import.load` mặc định **dời mốc thời gian về dòng đầu
tiên của chính file đó**. Với hai file đồng bộ, điều đó làm hai luồng lệch
nhau đúng bằng khoảng cách giữa mẫu đầu tiên của mỗi file. Test
`test_independent_rebasing_would_shift_the_streams` khóa lại hành vi này:
sau khi rebase độc lập, khoảng cách thật 110 ms thành 65 ms.

## Kết quả thực tế

- **105 unit test đạt, 0 failed** (`pytest`, 0.63 s). Trước đó 73 → 105.
- **Cả 5 environment firmware build SUCCESS** (`ld2451`, `ld2417`,
  `ble_navigation_demo`, `sensor_simulation`, `sensor_logger`).
  `sensor_logger`: RAM 6.8% (22356 B), Flash 22.3% (291741 B).
- **Pipeline end-to-end đã kiểm chứng** bằng log đúng định dạng firmware:
  `capture_hardware.py --from-file` → 2 CSV → `replay.load(rebase=False)` +
  `imu_import.load(rebase=False)` → 47 khung radar, 300 mẫu IMU, **cùng gốc**
  (đều bắt đầu 0, đều kết thúc 2990 ms).
- **4 kịch bản giả lập đều khớp kỳ vọng** với `compare_capture.py`:

  | Kịch bản | Kết quả |
  |---|---|
  | `straight` | yaw 0.00 dps, motion 100% STRAIGHT — OK |
  | `left_turn` | yaw +9.99 dps, motion 100% LEFT, 0 RIGHT — OK |
  | `right_turn` | yaw −9.99 dps, motion 100% RIGHT, 0 LEFT — OK |
  | `bumpy` | gyro thô peak 2.87 dps, firmware **không** nhận LEFT/RIGHT — OK |

  Nhịp ghi: radar median 65.0 ms, IMU median 10.0 ms, không có đứt quãng.

## Những gì chưa kiểm chứng được

- **Chưa có bản ghi thật nào trên board.** Board CP210x không tự reset được vào
  download mode; mọi lần nạp đều cần giữ nút BOOT thủ công. Các số liệu trên
  đến từ bộ dữ liệu **giả lập**, được ghi rõ là giả lập trong cả mã nguồn
  (`make_synthetic_capture.py`) và trong tài liệu.
- **Chưa xác minh LD2417 thật trên UART2.** Khung byte đã đối chiếu với ví dụ
  chính thức trong PDF và với decoder Python (`tests/test_ld2417.py`), nhưng chưa
  chạy qua phần cứng.
- **Chưa xác minh BMI160 thật qua I2C.** Chip ID `0xD1` và toàn bộ địa chỉ
  thanh lấy từ datasheet Bosch và driver kernel Linux, chưa đọc được từ module
  thật.
- **Chiều lắp BMI160 chưa biết.** Firmware không đoán trục; phải khai báo mount
  trước khi phát lại, nếu không cảnh báo có thể bị đảo trái–phải.
- **Chưa hiệu chỉnh zero-rate gyro.** Giá trị yaw khi đứng yên có thể trôi vài
  dps; cần một lượt đi thẳng 30 s để đánh giá.
- **Tỉ lệ `angle` của LD2417 chưa hiệu chỉnh.** `angle` là góc trong ±60° của
  module, không phải góc phía so với chính xe.

## Tài liệu

- `tools/rideguard-simulator/THU-LOG-THAT.md` — nối chân, nạp firmware, chuỗi
  thu 4 kịch bản, cách đọc kết quả, xử lý khi đối chiếu FAIL.
- `firmware/README.md` — mô tả environment `sensor_logger`.
- `contracts/sensor-simulation.md` — mục "Thu dữ liệu thật — logger ngoài giao
  thức mô phỏng".
