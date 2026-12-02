# Kiểm chứng mô phỏng cảm biến 2D — RideGuard Sensor Lab — 17/11/2026

Phạm vi: bộ mô phỏng desktop PySide6 (`tools/rideguard-simulator/`) và môi trường
firmware `sensor_simulation` của ESP32. Đã đọc mã hiện tại, hợp đồng giao thức
`contracts/sensor-simulation.md`, `git status` và giữ các thay đổi sẵn có. Không sửa
hợp đồng giao thức, không đụng demo BLE điều hướng, không push/deploy. Workspace có
nhiều thay đổi từ trước; không coi toàn bộ git diff là thay đổi của lượt này.

## Thay đổi

- **Firmware** (`firmware/include/sim_input.hpp`, `firmware/include/sim_state.hpp`,
  `firmware/src/sensor_simulation.cpp`):
  - Báo đúng **tên trường** bị từ chối trong khung `ERROR` (`field=`) thay vì chỉ báo
    mã lý do chung. Vẫn giữ nguyên mã `reason_code` cũ.
  - Đọc **toàn bộ** byte UART đang chờ rồi mới phân tích dòng. Trước đây phân tích
    nằm trong vòng đọc nên thời gian xử lý có thể làm UART RX tràn giữa dòng và làm
    lệch khung JSON.
  - Tăng RX buffer 8 KiB → 16 KiB; thêm mã lỗi `RX_DESYNC` khi dòng không bắt đầu
    bằng `{` (dấu hiệu mất byte từ phía trên).
- **Máy tính** (`rideguard_sim/serial_link.py`, `session.py`, `protocol.py`, `ui.py`):
  - `SerialLink` có biến cờ `ready`: sau khi mở cổng, **dọn nhiễu boot ROM** và chờ
    ổn định rồi mới cho phép gửi. Lý do: ESP32 đẩy 1780 byte không phải JSON vào
    UART ngay sau reset; gửi sớm làm board parse sai dòng đầu và khoá phiên.
  - `Session.wait_link_ready()`; UI hiển thị trạng thái "đang chờ board khởi động xong".
  - Chu kỳ IMU cấu hình được (`imu_period_ms`) và tính vào ngân sách Serial, nhờ vậy
    chạy 2× vẫn nằm trong giới hạn 80% của 921600 baud.
  - Chuỗi sự kiện lỗi từ bo ghi rõ `reason_code`/`field` thay vì chỉ "ESP32 ERROR".
- **Kịch bản kiểm chứng** (`hardware_scenarios.py`, `tests/test_sweep_acceptance.py`):
  - `settled()` lọc các khung UNKNOWN hợp lệ lúc khởi động/teardown nhưng **giữ lại**
    mọi lỗi sensor thật giữa lượt chạy.
  - Bảo vệ ngân sách Serial trước khi chạy; tự chọn chu kỳ radar/IMU vừa ngân sách
    cho biến thể tốc độ.

## Kết quả thực tế

- Unit test: **23 chạy, 23 đạt, 0 failed/skipped** (`pytest`, 0.2 s).
- Sweep trên ESP32 thật qua **COM5**, 921600 baud, **13 lượt — tất cả PASS**:
  10 kịch bản (0–9), biến thể 0.5× và 2×, và replay bản ghi thực.
  Tóm tắt mức cảnh báo thực tế do bo trả về:

  | Kịch bản | Trái | Phải |
  |---|---|---|
  | 0 · Xe trái tiến gần → chuyển làn trái | HIGH, MONITOR | NONE |
  | 1 · Đi thẳng · đường trống | NONE | NONE |
  | 2 · Xe phía sau trái tiến gần | MONITOR | NONE |
  | 3 · Xe phía sau phải tiến gần | NONE | MONITOR |
  | 4 · Xe trái · ego chuyển làn phải | HIGH, MONITOR | NONE |
  | 5 · Hai bên có xe · ego sang trái | MONITOR | HIGH, MONITOR |
  | 6 · Mục tiêu vào / ra FOV | MONITOR, NONE | MONITOR, NONE |
  | 7 · Rung hướng ngắn · kiểm tra lọc | MONITOR | NONE |
  | 8 · Mất radar trái trong cảnh báo | HIGH, MONITOR, UNKNOWN | NONE, UNKNOWN |
  | 9 · Mất IMU trong cảnh báo | HIGH, MONITOR, UNKNOWN | NONE, UNKNOWN |

  - Replay bản ghi thực (`samples/radar_recorded_excerpt.csv`, radar trái): board nhận
    đúng track 31 và trả **UNKNOWN** cho cả hai bên, đúng như thiếu IMU và radar phải.
- Giao diện: chụp offscreen 3 trạng thái (`.local/ui/`). Ở trạng thái chạy, bảng
  "KẾT QUẢ THỰC TỪ ESP32" hiển thị `Trái: MONITOR · TARGET_IN_ZONE` lấy từ RESULT
  của bo; đèn cảnh báo trên xe hiển thị màu ứng với mức của bo.
- Liên kết UART ở chế độ ứng dụng: 43/43 dòng JSON hợp lệ, 0 dòng hỏng.

## Nguyên nhân gốc của các lỗi đã gặp

Ba lỗi khác nhau từng làm sweep dừng giữa chừng; đã phân biệt được bằng thực nghiệm
trên bo thật, không phải bằng suy luận từ mã:

1. **Lỗi `JSON` ngay khi mở cổng.** ESP32 đẩy 1780 byte nhiễu boot ROM (đo được:
   một burst tại t≈0.2 s) vào UART. Host gửi `SESSION_START` trong lúc nhiễu còn
   trên đường truyền → board parse sai dòng đầu → `state.fault=true` và **khoá vĩnh
   viễn** mọi phiên sau đó. Sửa: `SerialLink` dọn nhiễu và chờ ổn định trước khi gửi.
2. **Lỗi `RX_DESYNC` giữa lượt chạy.** Byte bị rơi ở UART RX khi tốc độ gửi vượt
   khả năng vận chuyển. Mã lỗi mới cho phép xác nhận điều này. Sửa: firmware đọc hết
   byte trước khi phân tích, tăng RX buffer, và **host từ chối cấu hình vượt ngân
   sách** thay vì gửi rồi để bo phát hiện lỗi.
3. **`IMU_RANGE` / `TARGET_RANGE` báo nhầm.** Bản tin bị từ chối, khi gửi lại riêng
   lẻ thì board **nhận bình thường** → không phải sai miền giá trị. Nguyên nhân là
   byte rơi làm JSON parse dở dang, và firmware cũ chỉ báo mã chung. Sửa: báo thêm
   `field=` để chẩn đoán được chính xác; mọi bản tin "chạy lại được" đều hợp lệ.

## Chưa kiểm chứng / giới hạn

- **Không** kiểm chứng rằng firmware mới không bao giờ rơi byte ở tải cao hơn 1× với
  chu kỳ IMU 10 ms; hiện chỉ đạt khi giảm chu kỳ IMU cho bản thử 2×.
- **Không** kiểm chứng với bo khác ngoài đúng ESP32-COM5 của phiên này.
- Mô hình là xe phẳng 2D: không mô phỏng nghiêng xe, không mô phỏng sóng radar, không
  phải mô hình chứng minh an toàn giao thông. Vận tốc radar là **vận tốc không dấu
  của nhà sản xuất**, không phải vận tốc tiếp cận có dấu.
- Ảnh chụp giao diện lấy bằng Qt offscreen, không phải ảnh chụp màn hình thật.
- Chưa kiểm chứng lại toàn bộ demo BLE điều hướng sau khi sửa firmware; phần BLE
  được giữ nguyên và `navigationSetup(false)` tắt log trên Serial.
