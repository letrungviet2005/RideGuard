# Kiểm tra lại ESP32 và sample — 17/11/2026

Lượt kiểm tra buổi tối, sau các thay đổi simulator đã có trong workspace. Không coi toàn bộ file đang modified/untracked là thay đổi của lượt này. Không tìm thấy AGENTS.md trong repository/các thư mục tổ tiên đã kiểm tra. Không nạp lại flash, không sửa firmware, backend hoặc mobile. Bo đang chạy được kiểm qua COM5 (CP210x), 921600 baud; chưa chứng thực hash firmware đang nằm trong flash so với source hiện tại.

## Câu trả lời theo mã và kết quả thực

ESP32 **có trả cảnh báo**: target bên trái trong vùng → `MONITOR/TARGET_IN_ZONE`; target gần + gyro yaw dương được lọc/xác nhận → `HIGH/TURN_TOWARD_NEAR_TARGET`. Luồng chuẩn đã nhận HIGH trái lần đầu tại `t_ms=3220` trong lượt `hardware_acceptance.py`.

Đây là xử lý trên bo thật với radar/IMU **giả lập gửi qua USB**, không phải đọc radar hoặc BMI160 vật lý. Source `sim_input.hpp` validate các trục IMU nhưng gọi `motionUpdate(...gz_dps...)`; `sim_state.hpp` low-pass yaw và xác nhận theo thời gian; `sim_rules.hpp` kiểm y gần và bên target. Chưa dùng gia tốc, gx/gy, nhiệt độ, signed closing speed hoặc TTC để quyết định HIGH. Khi quay trả hướng cuối chuyển làn, yaw đổi dấu và có thể HIGH bên ngược; đây là giới hạn luật yaw, **không phải bằng chứng cảnh báo nguy cơ giao thông đúng**.

## Schema IMU trong ảnh người dùng

Ảnh mô tả log BMI160 có `timestamp_us`, accel/gyro RAW, accel theo g, gyro theo độ/s và `temperature_C`. Không tìm thấy file sample IMU dạng này trong `tools/samples` ở lượt kiểm tra.

- Thời gian: dùng `(timestamp_us − timestamp_us_đầu_phiên) / 1000` để chuyển sang ms tương đối; khi đưa vào protocol integer cần chính sách lượng tử và kiểm thứ tự. Nếu nhiều mẫu trong cùng ms, không được gửi cùng t_ms vì firmware yêu cầu timestamp tăng trong stream. Đồng hồ IMU và radar cần đồng bộ offset/clock riêng, không tự coi cùng thời điểm chỉ vì đều đổi sang ms.
- Gia tốc: `ax_g,ay_g,az_g × 9.80665` → `ax_mps2,ay_mps2,az_mps2`. Giữ thành phần trọng lực theo contract; mẫu đứng yên ngang lý tưởng `(0,0,9.80665)`.
- Gyro: `gx_dps,gy_dps,gz_dps` đã là độ/s, không đổi lần nữa từ rad/s.
- RAW là LSB, không gửi trực tiếp làm m/s² hoặc độ/s. Muốn đổi phải có cấu hình full-scale/sensitivity thực tế và calibration; ảnh chưa cung cấp những thông tin đó.
- `temperature_C` không có đầu vào tương ứng trong bộ luật hiện tại; chưa bù nhiệt/bias.
- Phải xác nhận cách gắn BMI160 để đổi trục về X tiến, Y trái, Z lên. `gz_dps>0` chỉ được coi là yaw trái sau khi đã đối chiếu hướng trục; gyro không phải cảm biến góc ghi đông.

Hiện parser replay chỉ đọc radar CSV hoặc D/E, **chưa có importer log IMU theo schema ảnh**. Các phép thử dưới đây dùng `imu.sample()` từ chuyển động xe phẳng, không chứng minh tương thích trực tiếp file BMI160.

## Kiểm tra đã chạy

Lệnh PowerShell từ gốc repo (mỗi lượt hardware chiếm COM, không chạy song song):

```powershell
Push-Location tools/rideguard-simulator
& .venv/Scripts/python.exe -X utf8 -m pytest -q
& .venv/Scripts/python.exe -X utf8 -m rideguard_sim.check_samples
& .venv/Scripts/python.exe -X utf8 hardware_acceptance.py --port COM5 --log-dir ../../.local/simulator-recheck-20261117
& .venv/Scripts/python.exe -X utf8 hardware_scenarios.py --port COM5 --log-dir ../../.local/simulator-recheck-20261117
& .venv/Scripts/python.exe -X utf8 hardware_sample_warnings.py --port COM5 --log-dir ../../.local/simulator-recheck-samples-20261117
Pop-Location
git diff --check
```

- Pytest: **23 passed, 0 failed/skipped**, 0.10 s. Không phải 23 test phần cứng.
- Checker sample: **4/4 file parse được**, miền dữ liệu và phép tính cột phụ đạt checker hiện có. Điều này không chứng minh chuyển động vật lý đúng.
- Hardware acceptance: đạt MONITOR/HIGH, LEFT/RIGHT/STRAIGHT, ACK pause/resume/stop và clear kết quả khi disconnect. Script báo 594 observations nhưng có lặp cùng RESULT trong các tick; log có **43 RESULT đúng session**, không gọi 594 là số phản hồi độc lập.
- Sweep hiện có: **13/13 lượt đạt assertion** (10 kịch bản, 0.5×, 2×, excerpt). Biến thể 2× dùng IMU 50 ms/radar 65 ms; không phải IMU 100 Hz ở 2×.
- Audit sample đầy đủ và gyro bẻ lái: **4/4 đạt**, dùng script mới `hardware_sample_warnings.py`; không ghi đè sample. Chạy hết từng file, baseline đi thẳng trước 14 s chỉ MONITOR trái, sau đó chuyển làn trái 3.5 m trong 4 s bằng mô hình và assert HIGH thật từ bo. Không bỏ UNKNOWN giữa phiên và không đếm lặp sequence RESULT.

Chi tiết bốn lượt audit:

- `empty_frames_45s_dual.csv`: thực tế 22.425 s sau chuẩn hóa; **167 RESULT độc lập** được harness quan sát; 13 HIGH trái trong cửa sổ chuyển làn, đầu tiên t=14460 ms.
- `left_approach_45s_dual.csv`: 44.980 s; **328 RESULT**, 13 HIGH trái, đầu tiên t=14470 ms.
- `left_approach_multi_45s_dual.csv`: 44.980 s; **268 RESULT**, 7 HIGH trái, đầu tiên t=14470 ms.
- `multi_target_45s_dual.csv`: 44.980 s; **190 RESULT**, 7 HIGH trái, đầu tiên t=14550 ms.

Độ trễ 460–550 ms ở đây tính **theo thời gian mô phỏng từ lệnh bắt đầu chuyển làn đến HIGH đầu tiên**, gồm quá trình yaw tăng theo quỹ đạo, low-pass, confirm và lịch RESULT. Không gọi đó là độ trễ truyền Serial thuần hoặc cam kết phản ứng với IMU thật.

Ví dụ RESULT thật của `left_approach_45s_dual.csv` (trích trường cần thiết, không phải JSON giả để demo):

```json
{
  "t_ms": 14470,
  "motion": "LEFT",
  "filtered_yaw_dps": 5.111393452,
  "left": {
    "level": "HIGH",
    "reason_code": "TURN_TOWARD_NEAR_TARGET",
    "track_id": 31,
    "radar_id": "LEFT"
  }
}
```

Không có ERROR trong log của bốn lượt sample; có thêm RESULT đến khi chờ STOP ACK nên tổng RX trong log có thể nhiều hơn số quan sát của harness. Không dùng con số này thay thế đánh giá latency hoặc xác nhận không mất byte. `git diff --check` đạt (chỉ cảnh báo quy đổi CRLF/LF, không lỗi whitespace). Kết thúc các script đã đóng COM trong `finally`; không dừng dịch vụ/process khác, không push/deploy.

Logs `.local/simulator-recheck-20261117/`, console `.local/simulator-recheck-sweep.log`, sample audit `.local/simulator-recheck-samples-20261117/`. Không commit dữ liệu log.

## Những điểm chưa ổn phát hiện trong lần đọc/test này

> **Cập nhật:** các mục 1 và 5 đã được xử lý ở lượt tối cùng ngày. Xem
> `docs/testing/simulator-result-timing-2026-11-17.md` cho phép đo, nguyên
> nhân và bằng chứng. Tóm tắt:
>
> - Mục 1 (nhịp RESULT): **không tái hiện được** khoảng trống 1,3 s ở bất kỳ
>   kịch bản nào đã thử. Đo được gap p50 ≈ 100,2 ms, p95 ≈ 102,3 ms,
>   max ≈ 104,7 ms, `sequence gaps = 0`, `parser_errors = 0`. Firmware xuất
>   RESULT **vô điều kiện** mỗi 100 ms (không phải chỉ khi trạng thái đổi),
>   nên không cần heartbeat mới. Nguyên nhân có khả năng cao là ở
>   **harness**: `settled()` lọc frame đầu tiên sai, và assert
>   "HIGH ⟹ motion khớp" bỏ sót cơ chế `hold_ms`. Cả hai đã sửa theo hướng
>   chặt hơn.
> - Mục 5 (giới hạn harness): `settled()` giờ quyết định frame khởi động từ
>   *thứ tự* frame thay vì cờ `valid` hiện tại. Vẫn còn một khoảng trống:
>   **mốc `ui` chưa được đo**, nên chưa có số đo "giao diện hiển thị trễ bao
>   lâu".
>
> Các mục 2, 3, 4, 6 giữ nguyên: chưa xử lý.

1. **Nhịp RESULT không giữ 10 Hz dưới tải.** Kịch bản hai target có 11 RESULT được harness quan sát trong 6 s; khoảng cách nhận lớn nhất **1302 ms** giữa hai RESULT đúng session. UI coi kết quả quá 1000 ms là không còn fresh. Source `sensor_simulation.cpp` dùng `while (Serial.available())` và vẫn `processLine()` ngay trong vòng đọc, mặc dù comment nói đọc hết trước rồi parse. Cần kiểm tra starvation/chi phí Serial và đo lại trước khi nghiệm thu nhịp ổn định. Không kết luận không mất byte chỉ vì không có ERROR.
2. **File `empty_frames_45s_dual.csv` không chứa khung rỗng.** Nó có 692 frames có target, span sau chuẩn hóa **22425 ms**. Generator bỏ nửa đầu không target, còn CSV parser chuẩn hóa về timestamp đầu tiên. Không dùng file này làm bằng chứng chạy 45 s hoặc radar báo empty. Test đường trống trong sweep là dữ liệu tổng hợp khác, đã chạy riêng.
3. **Generator chưa đồng nhất hình học/tốc độ.** `visible_to()` giới hạn radar trái chỉ thấy bodyY≥0 và radar phải bodyY<0 sau khi đã kiểm FOV; khác mô hình cho phép cả hai cùng thấy một xe. `sample()` trả y từ khoảng cách thân xe nhưng angle tính với mount +0.65 m; khoảng cách dừng tại min_range nhưng `v_kmh` vẫn giữ giá trị cũ. Không sửa/ghi đè các sample sẵn có trong lượt audit này.
4. **Replay CSV không tự bẻ lái.** `Session.step()` nhánh replay không gọi `scenarios.update()`, vì vậy chọn kịch bản “chuyển làn” không làm IMU replay tự rẽ. Script audit mới chủ động gọi chuyển làn tại 14 s, ghi META và dùng dữ liệu IMU tính từ chuyển động, không gửi nhãn HIGH cho bo.
5. **Harness hiện có có giới hạn.** `settled()` có thể bỏ cả UNKNOWN giữa phiên nếu tất cả `valid=false`; cờ valid không có nghĩa “chưa từng nhận”. Một số assert chỉ kiểm tồn tại HIGH, không kiểm latency. `verify_samples.py` đếm lại cùng RESULT và chỉ cần có RESULT là in PASS. Audit mới kiểm baseline/turn, unique seq và không bỏ UNKNOWN giữa phiên.
6. **Nhãn nguồn chưa chính xác với generated CSV.** UI gọi mọi replay là “radar ghi thực”; các file `tools/samples/generated` là tổng hợp. Không sử dụng nhãn đó để kết luận là dữ liệu đo thực. `radar_recorded_excerpt.csv` là trích đoạn người dùng cung cấp, còn IMU bổ sung vẫn giả lập/chưa đồng bộ.

Không tự thay assertion hoặc flash firmware để ép lượt test đạt. Các vấn đề trên được giữ làm đầu việc sửa tiếp; chưa thể kết luận mô phỏng/firmware đã hoàn thiện toàn bộ.
