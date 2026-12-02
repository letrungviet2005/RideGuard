# RideGuard_HUD_Simulator — Test & Verification Report

**Ngày cập nhật:** 2026-11-27  
**Dự án:** `RideGuard_HUD_Simulator` (độc lập, không làm ảnh hưởng đến dự án RideGuard chính)

---

## 1. So sánh & Khắc phục lỗi hiển thị ST7789

| Thông số | Driver `Adafruit_ST7789` cũ (Đen màn) | Driver `St7789Direct` (`SPI.h`) đã sửa & kiểm chứng |
| :--- | :--- | :--- |
| Thư viện | `Adafruit_ST7789` v1.11.0 + `Adafruit_GFX` | `SPI.h` trực tiếp (`st7789_direct.h`, không phụ thuộc thư viện ngoài) |
| SPI Frequency | `32 MHz` mặc định (quá nhanh với dây không CS) | **`10 MHz`** (`SPISettings(10000000, MSBFIRST, SPI_MODE3)`) |
| `MADCTL` (`0x36`) | `0xC0` kèm `_ystart = 80` | **`0x00`**, không offset (`X=0..239`, `Y=0..239`, RGB565 `0x55`) |
| Trình tự khởi tạo | `generic_st7789` | Hardware reset (`GPIO2`) → `0x01` → `0x11` → `0x3A,0x55` → `0x36,0x00` → `0x21` → `0x13` → `0x29` |
| Hiển thị lúc boot | Chờ task Core 0 mới vẽ | Vẽ ngay **2 mũi tên chevron EGO màu xanh lá** trong `setup()` trước khi vào `loop()` |

---

## 2. Kết quả Build, Unit Test & Kiểm thử Phần cứng ESP32 thật (`COM5`)

| Hạng mục | Trạng thái | Kết quả đo thực tế |
| :--- | :---: | :--- |
| **Build & Upload Firmware (`esp32_hud_sim`)** | **PASS** | PlatformIO `espressif32@6.12.0` (`nodemcu-32s`, `COM5`, `ESP32-D0WD-V3 rev3.1`, MAC `f4:65:0b:57:ca:f4`): **RAM `27,380 / 327,680 B (8.4%)`**, **Flash `436,177 / 3,145,728 B (13.9%)`**, `Hash of data verified`. |
| **Bộ kiểm thử tự động Python (`tests/test_hud_simulator.py`)** | **PASS** | **20 / 20 test cases PASS** trong `0.881s` (0 failures, 0 errors, 0 skipped). |
| **Kiểm thử giao tiếp USB Serial 460800 trên ESP32 thật** | **PASS** | `PING → PONG`, `MODE AI → MODE_AI`, `STOP → STOP`; **0 lỗi CRC/FMT** trên 467 gói CSV phát lại thực tế. |
| **Đo hiệu năng AI Random Forest 48 cây trên ESP32 thật** | **PASS** | **`infer_us`: min `485 µs`, avg `685.8 µs`, max `963 µs`** (< 1 ms, hoàn toàn không chặn Serial/HUD). |
| **Đo hiệu năng vẽ ST7789 dirty-rect trên ESP32 thật** | **PASS** | **`render_us`: min `3 µs` (không đổi vị trí), avg `6.0 ms`, max `10.2 ms`** (đáp ứng ~30 FPS mượt mà). |
| **Kiểm thử chuyển động đa mục tiêu thực tế trên ESP32 (`$HUD`)** | **PASS** | Replay `synthetic_sync_multi_lane_change.csv` tạo **47 gói `$HUD`**: ID `21` (trái tiến gần) di chuyển `(45,164) → (66,140) → (85,119) → (104,99)`; ID `22` (phải lùi xa) di chuyển `(159,130) → (171,146) → (182,160) → (203,186)`. |

---

## 3. Chi tiết 20 Test Cases (TC01–TC20)

| TC | Nội dung kiểm thử | Phần mềm / Unit Test | Phần cứng ESP32 thật (`COM5`) | Ghi chú |
| :-: | :--- | :---: | :---: | :--- |
| 01 | Không có phương tiện phía sau | **PASS** | **PASS** | `HUD targets=[]` khi boot & sau `STOP`; EGO xanh lá giữ nguyên. |
| 02 | Một phương tiện đi chính giữa phía sau | **PASS** | NOT TESTED (visual) | `test_02`: `hud_x = 120` thẳng hàng EGO. |
| 03 | Một phương tiện tiếp cận từ bên trái | **PASS** | **PASS** (`$HUD`) | ID `21`: `lat = -4.4 → -0.9 m`, `hud_x = 45 → 104 < 120`. |
| 04 | Một phương tiện tiếp cận từ bên phải | **PASS** | **PASS** (`$HUD`) | ID `22`: `lat = +2.3 → +4.8 m`, `hud_x = 159 → 203 > 120`. |
| 05 | Phương tiện tiến lại gần | **PASS** | **PASS** (`$HUD`) | ID `21`: `fwd = 15.3 → 3.3 m`, `hud_y = 164 → 99` (tiến lên gần EGO). |
| 06 | Phương tiện lùi xa | **PASS** | **PASS** (`$HUD`) | ID `22`: `fwd = 9.1 → 19.5 m`, `hud_y = 130 → 186` (lùi xuống dưới). |
| 07 | Phương tiện vượt qua vùng quan sát | **PASS** | NOT TESTED (visual) | `test_07` trên `synthetic_overtake_and_dropout.csv`. |
| 08 | Nhiều phương tiện xuất hiện đồng thời | **PASS** | **PASS** (`$HUD`) | 2 target (ID 21 & ID 22) theo dõi độc lập cùng lúc trên ESP32. |
| 09 | Phương tiện mất dấu & tái sử dụng ID | **PASS** | NOT TESTED (visual) | `test_09`: xóa sau 650 ms, ID tái sử dụng không trượt ảo. |
| 10 | Xe máy thay đổi hướng (IMU + Radar) | **PASS** | **PASS** (`$HUD`) | 400 mẫu IMU + 67 khung Radar phát độc lập, EGO giữ cố định `(120,44)`. |
| 11 | Pause và Resume | **PASS** | NOT TESTED (interactive) | `test_11` PASS; hỗ trợ lệnh `$CTRL,...,PAUSE/RESUME`. |
| 12 | Restart dataset | **PASS** | **PASS** (`RESET` ACK) | `test_12` PASS; ESP32 nhận `RESET` & xóa sạch HUD. |
| 13 | CSV sai định dạng | **PASS** | N/A | `test_13` từ chối sạch bằng `CsvFormatError`. |
| 14 | Timestamp không hợp lệ / thiếu timestamp | **PASS** | N/A | `test_14`: từ chối timestamp đi ngược; thiếu timestamp yêu cầu `assumed_hz`. |
| 15 | Mất kết nối USB Serial | **PASS** | NOT TESTED (unplug) | `test_15` ngắt an toàn, không treo app. |
| 16 | Gói tin lỗi CRC hoặc thiếu dữ liệu | **PASS** | **PASS** (`0 errs`) | `test_16` + 467 gói sạch trên `COM5`. |
| 17 | AI inference trên ESP32 | **PASS** | **PASS** | Random Forest 48 cây chạy thật trên ESP32 (`avg 685.8 µs`), trả xác suất `P(N/M/H)` thật (`ai_lvl` chuyển `0 → 1`). |
| 18 | Độ trễ từ CSV đến HUD | **PASS** | **PASS** (`render_us`) | AI `0.69 ms` + ST7789 dirty-rect `6.0 ms` avg trên ESP32 thật. |
| 19 | Độ ổn định khi replay liên tục | **PASS** | **PASS** (467 events) | Không reset watchdog, 0 lỗi gói tin trên 467 sự kiện liên tiếp. |
| 20 | Hiện tượng nhấp nháy màn hình | **PASS** (Static) | Cần xác nhận bằng mắt | Dirty-rect chỉ xóa vùng `38×38 px` đổi vị trí (`3 µs` khi tĩnh), không gọi `fillScreen` mỗi frame. |
