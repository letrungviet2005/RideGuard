# Điều tra khoảng trống RESULT — 17/11/2026

**Đang kiểm chứng, chưa nghiệm thu bản sửa.** Tiếp nối `simulator-recheck-2026-11-17.md`. Chỉ thay đường Serial, đo thời gian và hiển thị stale; không thay mẫu, thuật toán/ngưỡng cảnh báo hoặc BLE navigation.

## Tái hiện và nguyên nhân đo được

Phát hiện CP210x VID 10c4/PID ea60 tại COM5 bằng inventory. Baud 921600 giữ nguyên. Kịch bản 5 (hai xe), tốc độ 1x, physics/IMU 10 ms, radar 65 ms, mỗi lượt 6,01 giây mô phỏng. Bộ baseline chạy các kịch bản 5,5,5,1,0,8,9. Cấu hình radar: range 40 m, half FOV 60°, tối đa 4 target, noise/dropout/unassociated bằng 0. Ngưỡng giữ nguyên: yaw 2°/s, confirm 200 ms, hold 350 ms, near 18 m, stale 260 ms.

Baseline trên firmware cũ tái hiện rõ: lượt đầu kịch bản 5 nhận 11 RESULT, khoảng cách p50 328,081 ms, p95/max 1435,523 ms; không mất sequence RESULT. PC gửi 789 bản tin/203135 byte, hàng gửi tối đa 5; generate→enqueue p95 0,244 ms, enqueue→write p95 16,308 ms, write call max 4,930 ms. Chi tiết từng lượt trong `.local/timing-before-qpc/summary.json` và trace đi kèm.

Firmware vốn cố phát RESULT mỗi 100 ms, không chỉ khi trạng thái đổi. Nhưng vòng `while (Serial.available())` đọc từng byte không có giới hạn thời gian; dòng dữ liệu liên tục có thể ngăn vòng lặp tiến tới điểm xuất RESULT.

Đối chứng legacy trên cùng firmware có instrumentation, ba lượt kịch bản 5: khoảng trống PC max lần lượt 1163,949 / 1828,125 / 1688,883 ms. Thời gian vòng đọc RX tối đa tương ứng 1141,575 / 1806,008 / 1666,029 ms; parse một bản tin tối đa 1,020 / 0,534 / 0,547 ms; lần xuất trước khoảng 21 ms. Parser errors bằng 0. Đây là bằng chứng nghẽn lịch xử lý firmware, không chỉ giao diện cập nhật chậm. Instrumentation làm payload RESULT dài hơn; không coi số legacy instrumented là hoàn toàn đồng nhất baseline cũ.

## Thay đổi và thử nghiệm chưa đạt

- Trace PC trong bộ nhớ giới hạn 32768 sự kiện, có bộ đếm ghi đè; không ghi file đo trong serial worker. Đo generated/enqueue/write/receive/dequeue/panel/paint bằng `perf_counter_ns()` (QueryPerformanceCounter). Lượt dùng monotonic_ns trước đó có độ phân giải Windows 15,625 ms, đã được thay bằng baseline QPC.
- RESULT có `diag` gồm clock ESP32 `micros()`, thời gian parse, vòng RX, số byte/dòng/lỗi, RX peak và sequence/timestamp của ba stream. Không thêm log serial cho từng mẫu. `received_us` là thời điểm phần mềm đọc LF, không phải timestamp UART ISR. `write_us` thuộc lần emit trước (có thể là ACK); `emit_us` nằm trước serialize/write.
- Giới hạn vòng đọc 2048 byte hoặc 2 ms; giữ phần dòng chưa hoàn tất. Serialize RESULT vào buffer rồi ghi một khối.
- **Bản đầu chưa đạt:** đọc từng byte với budget 2 ms làm thiếu throughput; RX peak 16383, parser lỗi 35 ở cuối log, SESSION_STOP không ACK. Nhịp RESULT tốt hơn không đủ để kết luận sửa xong. Log lưu `.local/timing-after/` và `timing-after-console.log`.
- Bản tiếp theo chuyển đọc theo khối tối đa 256 byte; giới hạn được kiểm tra giữa các khối, không cắt giữa lúc xử lý khối. Build thành công; đang chờ kiểm chứng phần cứng. Không tăng baud/timeout, không đổi kích thước RX buffer.
- Giao diện hiện rõ phản hồi quá hạn trên 1000 ms; ngưỡng hiện hữu không đổi. Tuổi dữ liệu theo simulation và wall clock, PAUSE vẫn do logic cũ quản lý. Heartbeat không thay timestamp cảm biến.

## Cách đo và giới hạn

Không trừ clock PC với ESP32. Ghép bằng session/type/radar/sequence; xử lý wrap `micros()` khi tính khoảng cách. PC sample→RESULT chỉ tính lần đầu RESULT báo một sequence hợp lệ đã gửi: đây là phản hồi cho các mẫu quan sát được, không phải latency cho tất cả mẫu (RESULT có thể gộp nhiều input). Rate trong script mới tính trên toàn cửa sổ trace của session; summary cũ chưa tái tính có mẫu số khác, không dùng để so throughput trước/sau.

Panel/paint đo lúc callback cập nhật hoàn tất, không chứng minh thời điểm màn hình vật lý sáng pixel. Chưa chạy xong phép đo UI và hồi quy trên bản đọc khối; chưa có kết quả sau đủ điều kiện so sánh. Chưa xác nhận cải thiện khi BLE có client hoạt động đồng thời.

## Chạy lại từ gốc repository (PowerShell)

```powershell
Push-Location tools/rideguard-simulator
try {
  .venv/Scripts/python.exe -m pytest -q
  .venv/Scripts/python.exe -X utf8 measure_result_timing.py --out ../../.local/timing-after-v2
  .venv/Scripts/python.exe -X utf8 measure_result_timing.py --ui --scenarios 5 --duration 12 --out ../../.local/timing-ui-after
} finally { Pop-Location }
git diff --check
```

Script tự chọn khi chỉ có một CP210x; nếu nhiều bo phải kiểm inventory và truyền `--port`. Chỉ một tiến trình được giữ COM. `--legacy` dành riêng đo đối chứng đường xử lý cũ, không phải cấu hình sử dụng bình thường.

Đã chạy pytest: **26 passed**; build firmware thành công; `git diff --check` không lỗi whitespace (có cảnh báo CRLF). Hash `sim_rules.hpp`, `sim_state.hpp`, `sim_input.hpp`, `navigation_service.cpp` không đổi so với đầu lượt này. Giữ nguyên backup flash 4 MB `.local/esp32-com5-before-navigation-2026-11-17.bin`. Chưa tuyên bố nghiệm thu regression, UI hay phần cứng cảm biến thật.
