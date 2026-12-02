# Đo nhịp RESULT và importer IMU BMI160 — 17/11/2026 (lượt tối)

Lượt này làm hai việc: **đo** khoảng trống RESULT mà báo cáo trước ghi nhận (tối đa ~1,3 s), và **hoàn thiện importer log IMU BMI160**. Không sửa firmware, không đổi thuật toán/ngưỡng cảnh báo, không đụng backend/mobile, không push/deploy. Bo đang chạy qua COM5 (CP210x, 921600 baud), phát hiện bằng `serial.tools.list_ports` chứ không mặc định cứng COM5.

## 1. Có tái hiện được khoảng trống RESULT không

**Không tái hiện được ở bất kỳ kịch bản nào đã thử.** Đây là kết luận đo, không phải suy đoán.

Đo bằng `measure_result_timing.py`, đồng hồ PC cho mọi khoảng thời gian trên PC, đồng hồ `micros()` của ESP32 cho mọi khoảng thời gian trên board; **không trừ hai đồng hồ này với nhau**. Đối chiếu xuyên thiết bị dùng `seq`.

| Cấu hình | RESULT nhận | gap p50 | gap p95 | gap max | seq gap | TX queue peak |
|---|---|---|---|---|---|---|
| scenario 2, 1×, IMU 10 ms, 10 s | 100 | 100.10 ms | 102.01 ms | 103.92 ms | 0 | 6 |
| scenario 0, 1×, IMU 10 ms, 12 s | 120 | 100.21 ms | 102.34 ms | 104.72 ms | 0 | 6 |

Gap lớn nhất đo được: **104.72 ms**. Ngưỡng "không còn fresh" của UI là 1000 ms, nên còn dư ~9,5×. `seq gap = 0` nghĩa là **không RESULT nào bị mất**.

Số liệu "11 RESULT trong 6 s, gap 1302 ms" của lượt trước **không tái hiện** ở đây. Hai khác biệt có thể giải thích, và không thể phân biệt chắc chắn nếu không có log gốc của lượt đó:

- Lượt trước chạy sweep ngay sau một session khác trên cùng COM; board còn giữ session cũ và tiếp tục xuất RESULT, harness đếm phải frame của phiên cũ rồi loại.
- Frame đầu tiên của mỗi session luôn là `UNKNOWN/RADAR_STALE` vì radar RIGHT chưa có khung nào (xem mục 4). Trước đây `settled()` lọc frame đó; logic lọc cũ suy ra "chưa từng nhận" từ cờ `valid` hiện tại, vốn sai (mục 4).

**Không tuyên bố đã sửa lỗi 1,3 s** vì không tái hiện được. Các số liệu trên là bằng chứng cho rằng ở cấu hình đã thử, nhịp RESULT giữ 10 Hz và không mất sequence.

### Nhịp mong đợi của giao thức

Contract quy định `RESULT` 10 Hz. Firmware xuất vô điều kiện theo `millis()-lastOutput>=100` (`firmware/src/sensor_simulation.cpp`), **không** phải "chỉ khi trạng thái đổi". Nên không cần heartbeat mới: RESULT đã là heartbeat theo đồng hồ. Điều cần là heartbeat **báo đúng tuổi dữ liệu** — và firmware đã làm: `sensors.*.sim_age_ms` và `wall_age_ms` cho từng stream.

### Khi nào khoảng trống thật sự xảy ra

Một lần trong khi chạy sweep liên tiếp, lượt thứ hai gặp `TX backlog: session stopped`. Đây là hướng đúng của lỗi:

- Hàng đợi TX có `maxsize=64`; khi worker ghi UART bị nghẽn tạm thời (COM bận), hàng đợi dồn và đầy → session dừng. `SerialLink.send()` ném `RuntimeError` và dừng session, **không** âm thầm drop bản tin.
- Đo được `enqueue -> UART write`: p50 **7.01 ms**, p95 **14.74 ms**, max **23.89 ms**. Đây là điểm dễ nghẽn nhất.
- Firmware không có "chỉ xuất khi trạng thái đổi", nên khi nó không nhận được dữ liệu mới nó **không im lặng**: sau `stale_ms` (260 ms) nó báo `IMU_STALE`/`RADAR_STALE` → cả hai đèn UNKNOWN. Đây là hành vi an toàn đúng theo contract.

Lượt này chạy sweep liên tiếp 3 lần sau khi sửa harness: **3/3 đạt 13/13**, không tái hiện TX backlog.

## 2. Đo tại từng điểm

`rideguard_sim/timing.py` (`TimingTrace`) ghi 4 mốc, tất cả bằng `time.perf_counter_ns()` của PC:

| Mốc | Nơi ghi | Ý nghĩa |
|---|---|---|
| `generated` | `Session.send()` | simulator tạo bản tin |
| `enqueue` | `SerialLink.send()` | bản tin vào hàng đợi gửi (kèm độ dài hàng đợi) |
| `write` | worker thread | bản tin **thực sự** ghi ra UART (kèm số byte) |
| `receive` | worker thread | RESULT parse xong từ UART (kèm `diag` và `sensors`) |

Trace chỉ nằm trong RAM (`deque` có giới hạn 32768, đếm `dropped`), **không ghi ra Serial**, nên không tự gây nghẽn đường truyền.

Phía ESP32, `RESULT.diag` trả về chính đồng hồ của board: `emit_us`, `write_us` (thời gian ghi UART), `parse_max_us` (parse dòng nặng nhất), `rx_slice_max_us` ( lát đọc nặng nhất), `rx_peak` (đỉnh byte chờ trong buffer), `rx_lines`, `parser_errors`, và `streams[] = [seq, t_ms, lf_us, processed_us]` cho IMU/LEFT/RIGHT.

Kết quả đo (scenario 0, 12 s, 1×):

- `RESULT gap (PC clock)`: p50 100.21 / p95 102.34 / max 104.72 ms
- `RESULT gap (ESP32 clock)`: p50 100.31 / p95 101.47 / max 101.99 ms — hai đồng hồ **độc lập** cùng cho thấy 10 Hz
- `first valid -> RESULT`: **106.97 ms** (mẫu cảm biến đầu tiên → RESULT đầu tiên thấy nó hợp lệ)
- `ESP32 UART write`: p50 12.45 ms; `parse_max_us` 516 µs; `rx_slice_max_us` 2499 µs; `rx_peak` 1328 byte
- `parser_errors` 0, `sequence gaps` 0
- TX: 564 946 byte / 12 s = **47 079 B/s**, ngân sách cho phép 73 728 B/s

### Phân biệt bốn nguyên nhân

| Giả thuyết | Kết luận | Bằng chứng |
|---|---|---|
| Firmware chỉ xuất khi trạng thái đổi | **Sai** | `sim::result()` được gọi mỗi 100 ms vô điều kiện; đo được 100 RESULT/10 s kể cả khi trạng thái không đổi |
| Firmware xử lý chậm | **Không phải** | `parse_max_us` ≤ 516 µs, `rx_slice_max_us` ≤ 2,5 ms; gap max 104,72 ms |
| Mất dữ liệu Serial | **Không xảy ra ở cấu hình đã đo** | `parser_errors` 0, `sequence gaps` 0, `rx_peak` 1328 ≪ 16384 byte |
| Giao diện cập nhật chậm | **Không đo được ở headless** | UI timer 16 ms (`contracts/sensor-simulation.md`); mốc `ui` chưa được đo — xem mục 5 |

## 3. Importer IMU BMI160

### Quy tắc đã áp dụng

| Cột nguồn | Xử lý |
|---|---|
| `timestamp_us` | → **ms tương đối** so với mẫu đầu tiên; mẫu trùng mili-giây được lượng tử tiếp để timestamp tăng nghiêm ngặt (firmware yêu cầu `t` tăng trong stream) |
| `ax_g,ay_g,az_g` | **× 9.80665** → `ax_mps2…`; giữ thành phần trọng lực, đứng yên ngang = `(0,0,9.80665)` đúng contract |
| `gx_dps,gy_dps,gz_dps` | **giữ nguyên**, đã là °/s, không đổi lần hai |
| `ax_raw…gz_raw` | **không dùng** |
| `temperature_C` | chỉ metadata, không ảnh hưởng cảnh báo |

**RAW không tự quy đổi.** RAW là số LSB; muốn ra m/s² hoặc °/s phải có full-scale và sensitivity thực tế của thiết bị cùng calibration. Chưa có cấu hình đó thì importer bỏ qua cột RAW và ghi rõ trong panel IMU — không đoán.

### Trục và chiều lắp

Protocol cần trục **xe**: X tiến, Y trái, Z lên. Cảm biến nằm trên board, board gắn lên xe, nên trục cảm biến chỉ thành trục xe **sau khi khai báo cách gắn**. Importer bắt buộc khai báo, không đoán:

- `identity` — cảm biến X/Y/Z đã là X/Y/Z của xe.
- `xyz<-x,z,y` — X xe ← Z cảm biến, Y xe ← Z cảm biến, Z xe ← Y cảm biến (board nằm ngang).
- `xyz<-x,-y,z` — dấu `-` đảo chiều trục đó.
- `identity,yaw=-1` — đảo chiều yaw (cảm biến úp ngược).

Mount sai làm lật cảnh báo trái↔phải, nên nó là tham số bắt buộc, không phải tuỳ chọn. `gz_dps>0` chỉ có nghĩa "yaw sang trái" **sau khi** đã xác nhận chiều lắp; gyro đo vận tốc góc, không phải góc ghi đông.

### Bằng chứng trên bo thật

Lượt chạy `hardware_imu_import.py` với radar `left_approach_multi_45s_dual.csv` + IMU `imu_bmi160_45s.csv` (mount `identity`), 12 s:

```
RESULT from board: 120
  left  levels=['HIGH','MONITOR','UNKNOWN'] reasons=['RADAR_STALE','TARGET_IN_ZONE','TURN_TOWARD_NEAR_TARGET']
  right levels=['MONITOR','UNKNOWN'] reasons=['RADAR_STALE','TARGET_IN_ZONE']
  motion=['LEFT','STRAIGHT','UNKNOWN']
  filtered_yaw_dps=7.999998093
  parser_errors=0 rx_lines=2852
  sensors={"IMU":{"valid":true,...,"wall_age_ms":1},"LEFT":{"valid":true,...},"RIGHT":{"valid":true,...}}
PASS: recorded BMI160 IMU accepted by the board, no IMU_STALE, no parser error
```

- `filtered_yaw_dps = 7.999998093` khớp `gz_dps = 8.0` trong file ⇒ **đường đi của gyro đúng**, không phải trùng hợp.
- `motion = LEFT` và `TURN_TOWARD_NEAR_TARGET` (HIGH) sinh ra từ yaw của file.
- `parser_errors = 0`, không `IMU_STALE`, cả 3 stream `valid: true`.
- `RADAR_STALE` xuất hiện ở cuối lượt vì IMU hết trước radar; không liên quan tới importer.

### Đồng hồ IMU và radar là hai đồng hồ khác nhau

Importer có tham số `offset_ms` dịch đồng hồ IMU sang đồng hồ radar. Mặc định 0. Không tự coi hai mốc bằng nhau chỉ vì cùng đơn vị ms. Đây là **giới hạn còn lại**: việc canh offset vẫn là thao tác thủ công của người dùng, chưa tự động.

## 4. Hai lỗi harness đã phát hiện và sửa

Cả hai là lỗi của **harness**, không phải của firmware. `firmware/src/sensor_simulation.cpp` không thay đổi một dòng trong lượt này.

### 4.1 `settled()` suy ra "chưa từng nhận" từ cờ `valid` hiện tại

Frame RESULT đầu tiên của mỗi session luôn là `UNKNOWN/RADAR_STALE`: board xuất RESULT đầu tiên ở `t=10 ms`, còn khung radar RIGHT đầu tiên tới ở `t=65 ms`. Frame đó có `IMU.valid=true, LEFT.valid=true, RIGHT.valid=false`. Code cũ dùng "cả 3 `valid` đều false" để suy ra frame khởi động → frame này **lọt vào** tập `live` → assert `levels['left']=={'NONE'}` fail.

Sửa: quyết định frame khởi động từ **thứ tự** frame, không từ cờ hiện tại — một frame là frame khởi động khi nó đến trước thời điểm mọi sensor đã từng hợp lệ. Sau đó, UNKNOWN ở giữa phiên vẫn được giữ và vẫn là quan sát thật.

### 4.2 Assert "HIGH ⟹ motion khớp" bỏ sót cơ chế `hold_ms`

Firmware giữ HIGH tối đa `hold_ms` (350 ms) sau khi yaw rơi xuống dưới ngưỡng (`sim_rules.hpp`: `s.highUntil[side]=s.now+s.rules.hold`). Trong kịch bản 5 (quay trả hướng), các frame đó có `motion=STRAIGHT` nhưng `left=HIGH` — **đúng** theo contract.

Đo tần suất trên cùng cấu hình, 4 lượt liên tiếp: **3–4 frame mỗi lượt, 100% tái hiện**, đều ở `t ≈ 3890–4180 ms`, `filtered_yaw_dps` đi từ ~1,8 về ~0. Trước đây sweep "pass" là do may mắn, vì assert này **luôn sai** chứ không phải đôi khi sai.

Sửa: frame HIGH phải **hoặc** đang quay về phía đó, **hoặc** nằm trong cửa sổ hold kể từ một frame HIGH đang quay về phía đó. Đây là siết chặt hơn, không phải nới lỏng.

Sau khi sửa: sweep **3/3 lượt liên tiếp đạt 13/13**.

## 5. Kiểm chứng

```powershell
Push-Location tools/rideguard-simulator
& .venv/Scripts/python.exe -X utf8 -m pytest -q
& .venv/Scripts/python.exe -X utf8 tests/ui_smoke.py
& .venv/Scripts/python.exe -X utf8 hardware_acceptance.py --port COM5
& .venv/Scripts/python.exe -X utf8 hardware_scenarios.py --port COM5
& .venv/Scripts/python.exe -X utf8 measure_result_timing.py --port COM5 --scenario 2 --duration 10
& .venv/Scripts/python.exe -X utf8 hardware_imu_import.py --port COM5 --radar ../samples/generated/left_approach_multi_45s_dual.csv --imu ../samples/generated/imu_bmi160_45s.csv --mount identity
Pop-Location
```

| Hạng mục | Kết quả |
|---|---|
| `pytest` | **58 passed** (23 cũ + 25 importer + 6 session + 4 timing) |
| UI smoke | SMOKE OK |
| `hardware_acceptance.py` | PASS — left `['HIGH','MONITOR']`, motion `['LEFT','RIGHT','STRAIGHT']`, 595 quan sát |
| `hardware_scenarios.py` | **13/13**, chạy 3 lượt liên tiếp đều đạt |
| `hardware_imu_import.py` | PASS — `filtered_yaw_dps=7.999998093`, HIGH từ gyro trong file |
| `git diff --check` | đạt (chỉ cảnh báo CRLF/LF) |

**Kết quả cảnh báo không đổi ngoài phạm vi sửa.** Ngưỡng, thuật toán và file firmware không đổi. Hai thay đổi trong harness chỉ ảnh hưởng **việc lọc quan sát**, và cả hai được sửa theo hướng *chặt hơn* về mặt kiểm chứng, không phải *dễ hơn*.

## 6. Thay đổi

| File | Nội dung |
|---|---|
| `rideguard_sim/imu_import.py` | mới — importer BMI160: µs→ms, g→m/s², giữ dps, mount tường minh, không quy đổi RAW |
| `rideguard_sim/make_imu_sample.py` | mới — sinh log BMI160 **tổng hợp** để test importer |
| `rideguard_sim/session.py` | `load_imu()`/`clear_imu()`, luồng IMU replay, ghi provenance `RECORDED_IMU_SOURCE` |
| `rideguard_sim/ui.py` | nút *Nhập log IMU (BMI160)*, combobox *Gắn BMI160*, ô *Lệch đồng hồ IMU*, nhãn nguồn |
| `measure_result_timing.py` | viết lại theo API mà `tests/test_timing.py` mong đợi (`stats`, `summarize`) |
| `hardware_scenarios.py` | sửa `settled()` và assert HOLD (mục 4) |
| `hardware_imu_import.py` | mới — chứng minh board chấp nhận IMU ghi thực |
| `tests/test_imu_import.py`, `tests/test_imu_session.py` | mới — 31 test |

## 7. Giới hạn còn lại

1. **Khoảng trống 1,3 s không tái hiện được.** Các con số đo ở đây cho thấy 10 Hz ổn định và không mất sequence, nhưng **không** chứng minh nguyên nhân gốc của lượt trước đã được xử lý. Nếu lượt sau gặp lại, cần log của chính lượt đó — đặc biệt `diag.rx_peak`, `diag.parser_errors` và độ sâu hàng đợi TX.
2. **Mốc `ui` chưa đo.** Trace có stage `ui` nhưng UI chưa ghi nó. Chưa có số đo "giao diện hiển thị trễ bao lâu" — mục 2 của yêu cầu chưa đóng hoàn toàn.
3. **Offset đồng hồ IMU/radar thủ công.** Importer có `offset_ms` nhưng không tự tìm offset. Với hai log từ hai thiết bị khác nhau, người dùng vẫn phải canh.
4. **`temperature_C` chưa dùng.** Bộ luật hiện không có đầu vào nhiệt độ; chưa bù nhiệt/bias gyro.
5. **RAW vẫn chưa dùng được.** Cần full-scale/sensitivity/calibration thật của BMI160 trên board của bạn mới quy đổi được. Importer sẽ sẵn sàng khi có cấu hình đó.
6. **`enqueue -> UART write` max 23,89 ms** là điểm nghẽn duy nhất còn lại. Nó không xảy ra trong các lượt đã đo, nhưng khi xảy ra thì hàng đợi 64 chỗ có thể đầy. Chưa có biện pháp nào ngoài việc giảm tải.
7. **File `empty_frames_45s_dual.csv` vẫn không có khung rỗng** và `tools/samples/generated` vẫn là dữ liệu tổng hợp — nhãn nguồn trong UI đã sửa để phân biệt, nhưng đừng dùng làm bằng chứng dữ liệu đo thực.

Logs: `.local/simulator-logs/`, `.local/timing/`, `.local/imu-import/`. Không commit dữ liệu log.
