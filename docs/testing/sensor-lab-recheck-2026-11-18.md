# Kiểm tra Sensor Lab, ESP32 và CSV — 18/11/2026

## Kết luận hiện tại

**Chưa thể nghiệm thu toàn luồng trên bo hiện tại:** COM5 có CP210x VID 10c4/PID ea60 nhưng chương trình đang chạy tự giới thiệu `# LD2417 USB logger san sang` ở **460800 baud**. Đây không phải phản hồi JSON của `sensor_simulation` mà ứng dụng chờ ở **921600 baud**. Không nạp/ghi đè flash trong lượt kiểm tra này; giữ logger hiện có.

Luồng Sensor Lab đúng là: PC đọc CSV → đổi sang bản tin JSON `IMU`/`RADAR_FRAME` → gửi xuống ESP32; ESP32 xử lý → gửi `RESULT` về PC. CSV không được gửi nguyên văn xuống bo; RESULT cũng không cần gửi ngược xuống ESP32. Firmware logger thu dữ liệu và firmware mô phỏng xử lý dữ liệu là hai chương trình khác nhau.

## Kiểm tra đã thực hiện

- Không tìm thấy AGENTS.md trong repository khi rà. Kiểm tra git status, giữ các thay đổi có sẵn, gồm importer BMI160 và firmware logger mới.
- Python suite hiện tại: **105 passed, 0 failed** (0,58 giây). Không dùng kết quả này thay cho test phần cứng.
- Phát hiện cổng bằng `serial.tools.list_ports -v`: COM5, CP210x, serial 0001.
- `measure_result_timing.py --port COM5 --scenario 5 --duration 10`: **không chạy được kịch bản**, `SESSION_START ACK missing`. Không có RESULT để tính p50/p95/max mới.
- `hardware_acceptance.py`: hai lần không đạt ở bước START, gồm lần sau thao tác reset; timeout ACK. Không phải kết quả warning sai vì chưa vào phiên.
- Đọc thụ động ở 921600 trong 3 giây: 0 byte. Bắt log reset ở 115200 thấy `boot:0x13 (SPI_FAST_FLASH_BOOT)` và entry của application: bo đã boot từ flash, không phải đang đợi download.
- Bắt phần application ngay sau boot: 460800 giải mã được dòng `# LD2417 USB logger san sang`; các mức 9600/57600/115200 và 921600 không cho phản hồi JSON hợp lệ. Thay baud ở đây chỉ để nhận diện chương trình hiện hữu, không phải cách sửa nhịp RESULT hay đổi hợp đồng simulator.
- Đã đóng các tiến trình Serial do lượt này tạo. Không dừng dịch vụ khác, không thay firmware, backend/mobile, ngưỡng hoặc mẫu CSV.

Lệnh đầu dùng interface CLI cũ của script timing bị argparse từ chối; sau đọc source hiện tại đã dùng đúng `--port/--scenario/--log-dir`. Không tính lần lỗi cú pháp là test trên bo.

Bằng chứng local: `.local/recheck-2026-11-18-timing.log`, `.local/recheck-2026-11-18-acceptance*.log`, `.local/esp32-boot-2026-11-18.bin`, `.local/esp32-baud-probe-2026-11-18.json`, `.local/csv-audit-2026-11-18.json`.

## CSV có đúng hình IMU đã gửi không?

Hai file `tools/samples/generated/imu_bmi160_45s.csv` và `imu_bmi160_synthetic.csv` đều có đúng 14 cột theo hình:

```text
timestamp_us,ax_raw,ay_raw,az_raw,gx_raw,gy_raw,gz_raw,ax_g,ay_g,az_g,gx_dps,gy_dps,gz_dps,temperature_C
```

- Bản 45 giây: 4501 mẫu, timestamp cách 10000 µs, không cần lượng tử lại thời gian.
- Bản 10 giây: 1001 mẫu, cùng nhịp 100 Hz, không cần lượng tử lại.
- Importer đổi µs sang ms, `g × 9.80665` sang m/s²; giữ gyro °/s. RAW không dùng để suy ra đơn vị khi chưa có range/sensitivity thực; nhiệt độ giữ trong metadata, không đi vào luật warning.
- **Đúng schema không có nghĩa là dữ liệu đo thật:** cả hai do generator tạo, `gz_dps` luôn +8.0. Chúng chỉ phù hợp thử quay trái đều với mount identity; không chứng minh chuyển động đi thẳng, rẽ phải, đổi làn, rung đường hoặc đồng bộ cảm biến thật. RAW dùng hệ số giả định của generator, không chứng minh calibration BMI160.
- Trục X/Y/Z của xe và dấu yaw cần xác nhận khi dùng cảm biến thật. Importer hiện có mặc định `identity`; không nên hiểu mô tả “bắt buộc khai báo mount” là phần mềm đã ngăn mọi trường hợp bỏ quên cấu hình.
- Nhãn UI “GHI THỰC” dựa vào chế độ import CSV, không xác nhận provenance của file. CSV trong `generated` vẫn là giả lập dù UI dùng nhãn đó.

Radar dùng schema riêng, không cần có các cột IMU. Cả 5 CSV radar hiện có đều được importer chấp nhận:

- `left_approach_45s_dual.csv`, `left_approach_multi_45s_dual.csv`, `multi_target_45s_dual.csv`: mỗi file 1386 khung hai phía, kết thúc 44980 ms.
- **`empty_frames_45s_dual.csv`: 692 khung, kết thúc 22425 ms, 0 khung rỗng.** Tên file gây hiểu nhầm; không dùng nó làm bằng chứng kiểm thử 45 giây mất radar/khung rỗng. Giữ nguyên dữ liệu mẫu.
- `radar_recorded_excerpt.csv`: 7 khung, 378 ms, khi chọn LEFT chỉ có radar LEFT. Replay hết file sẽ STOP, không lặp; thiếu radar RIGHT hoặc IMU có thể khiến UNKNOWN. Phiên ngắn này không phù hợp quan sát warning lâu trên UI.

## Chạy lại đúng chế độ

Muốn xem warning của dữ liệu CSV trên ESP32: cần firmware **sensor_simulation**, 921600 baud; chọn cổng vừa quét, nhập radar CSV và IMU CSV, khai báo mount/offset rồi START. Dùng cặp `left_approach_45s_dual.csv` + `imu_bmi160_45s.csv` để thử dữ liệu giả lập đủ hai radar và IMU. Hai file này không phải log cùng clock cảm biến thật, không đánh dấu tùy chọn log đồng bộ thật chỉ vì thời lượng gần bằng nhau.

Nếu muốn giữ bo để thu radar thật: dùng công cụ/baud/protocol của logger hiện hữu; ứng dụng Sensor Lab không tự biến logger thành bộ xử lý RESULT. Chưa xác minh logger đang nạp trùng source `sensor_logger.cpp` trong repository; banner là bằng chứng duy nhất về danh tính application.

PowerShell từ gốc repository, sau khi bo chạy đúng firmware mô phỏng:

```powershell
& tools/rideguard-simulator/.venv/Scripts/python.exe -m serial.tools.list_ports -v
Push-Location tools/rideguard-simulator
try {
  .venv/Scripts/python.exe -m pytest -q
  .venv/Scripts/python.exe -X utf8 hardware_acceptance.py --port COM5 --log-dir ../../.local/recheck
  .venv/Scripts/python.exe -X utf8 hardware_scenarios.py --port COM5 --log-dir ../../.local/recheck
  .venv/Scripts/python.exe -X utf8 measure_result_timing.py --port COM5 --scenario 5 --duration 10 --log-dir ../../.local/recheck
} finally { Pop-Location }
.\scripts\run-simulator.ps1
```

COM5 chỉ là cổng đã phát hiện lần này. Đóng Serial Monitor/test trước khi mở app. Chưa chạy lại sweep, warning CSV hay UI thật thành công ngày 18/11; không gộp số liệu lịch sử vào nghiệm thu hiện tại.
