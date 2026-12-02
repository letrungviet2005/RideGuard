# AI trên PC và so sánh với Bộ luật ESP32

Cập nhật **19/11/2026**. Đã huấn luyện trên RideGuard_Synthetic_v1 và thêm chế độ so sánh vào Sensor Lab hiện có. AI chạy trong tiến trình Python riêng trên máy tính, chưa nạp vào ESP32. Bộ luật, firmware logger và BLE không thay đổi trong lượt này.

## Chuẩn bị dataset và môi trường

Đặt dataset ở `data/RideGuard_Synthetic_v1/` từ gốc repo, có `README_VI.md`, `sessions.json`, `summary.json`, `generate.py`, `validate.py` và `sessions/`. Không chạy generate.py để ghi đè dataset đã nhận. Dataset là **100% SYNTHETIC**, không phải log cảm biến thực.

Dataset đã được Git ignore (cả `data/` và đường dẫn cụ thể). Model, feature cache, prediction CSV, log và ảnh nằm trong `.local/ai/` ngoài Git. Code, cấu hình, dependency và tài liệu giữ trong Git. Không có model được tải tự động từ Internet.

PowerShell tại **gốc repository**. Dùng venv AI riêng với Python 3.11 trở lên; không thay venv simulator:

```powershell
# Chỉ tạo venv khi chưa có:
python -m venv ai/.venv
& ai/.venv/Scripts/python.exe -m pip install -r ai/requirements-training.txt
& ai/.venv/Scripts/python.exe -X utf8 data/RideGuard_Synthetic_v1/validate.py
```

Phải thấy `status: PASS` trước train. `train` cũng tự chạy lại validator bằng đúng interpreter AI và dừng nếu validator lỗi. Dependency đã pin: NumPy 2.2.6, SciPy 1.15.3, scikit-learn 1.6.1, joblib 1.4.2, threadpoolctl 3.6.0; pyserial 3.5 phục vụ harness bo. Không cần backend, Docker hoặc mobile.

`ai/configs/sensor-lab.json` chứa đường dẫn **tương đối từ gốc repository**, dataset, thư mục artifact, seed và feature schema. Entry point tự tìm gốc repo từ vị trí script, không phụ thuộc ổ C hoặc thư mục hiện tại của shell.

## Tạo feature, train, evaluate

Các lệnh dưới chạy từ gốc repo:

```powershell
# Tùy chọn: xuất ma trận feature train và metadata hàng, không fit model:
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py features --split train --output .local/ai/my-features

# Train mới; mặc định xuất vào .local/ai/synthetic-v1:
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py train

# Chỉ đánh giá lại model đã đóng băng; không fit/chọn model:
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py evaluate --output .local/ai/my-evaluation
```

`train` từ chối khi thư mục artifact đã tồn tại. Bộ hiện tại đã được train; **không xóa artifact để chạy đè**. Khi cần tái lập một build khác, tạo config mới với output khác:

```powershell
$trainingConfig = Get-Content ai/configs/sensor-lab.json -Raw | ConvertFrom-Json
$trainingConfig.artifacts = '.local/ai/synthetic-v1-reproduction'
$trainingConfig | ConvertTo-Json | Set-Content .local/ai-reproduction.json -Encoding utf8
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py train --config .local/ai-reproduction.json
```

Không dùng kết quả test để thay config/tuning rồi báo lại trên cùng test như đánh giá độc lập. Mọi phiên con/augmentation phải giữ split và parameter_group cha. Dataset v1 có 80 train, 20 validation, 20 test; không sử dụng hàm chia hash của foundation để chia lại bộ này.

Code shared ở `tools/rideguard-simulator/rideguard_sim/ml/`. `features.py` và `stream.py` không đọc label/oracle. `training.py` đọc labels để fit/evaluate; `evaluation.py` dùng các trường oracle trong nhãn để đo thời điểm cảnh báo. Adapter vẽ oracle nằm riêng trong `DatasetReplay.load_visual_oracle/update_visual_only`, không truyền oracle vào feature hay Serial.

## Mở hai màn hình

[Hướng dẫn timeline và đối chiếu nhãn](so-sanh-timeline.md): dải cảnh báo từng bên, nút nhảy bất đồng sau STOP, tổng HIGH và báo cáo đủ 20 test session, không train lại.

Từ gốc repo:

```powershell
.\scripts\run-simulator.ps1
```

Hoặc từ `tools/rideguard-simulator`:

```powershell
.venv/Scripts/python.exe -X utf8 -m rideguard_sim
```

1. Bật **So sánh Bộ luật / AI** khi phiên đã STOP. App giữ chế độ một màn hình cũ khi không bật.
2. Chọn `Dataset session` rồi bấm **Nạp session dataset (radar + IMU)**. Ví dụ `RG10_03 · test · left_lane_change`. Không cần nhập riêng từng CSV, chọn radar LEFT hay đổi offset cho dataset này.
3. Adapter đọc cả radar_frames/targets và IMU trên một clock. Giữ mọi `OK/0`, bỏ truyền khung `DROPPED` đúng nghĩa mất khung; không biến mất khung thành rỗng. Phát **0,5×** để giữ đủ 200 Hz IMU và radar 65 ms tại Serial 921600, không downsample. Dataset giữ timestamp µs; mọi timestamp hiện tại đều chia hết 1000 nên chuyển sang giao thức ms chính xác, không làm tròn ngầm.
4. Nếu có ESP32: quét cổng, chọn đúng CP210x/bo, **921600**, kết nối. Cần firmware `sensor_simulation`, không phải logger. Bắt đầu/Reset cần **ACK SESSION_START** đúng session/seq trước khi phát. Không tự nạp firmware nếu handshake lỗi; xem [nạp tay](../testing/manual-firmware-2026-11-18.md).
5. Bấm **Bắt đầu / Reset phiên**. Worker nạp model cục bộ trong `ai/.venv`. 1 giây sensor time đầu là `WARM_UP/UNKNOWN`; sau đó mới suy luận. Thiếu/hỏng/sai schema model báo lỗi, không dùng NONE thay thế.
6. Trái **Bộ luật · ESP32** chỉ lấy RESULT thực từ bo. Khi không nối bo, vẫn chạy dữ liệu/AI, bên trái ghi chưa có phản hồi, đèn UNKNOWN. Phải có RESULT hợp lệ mới đối chiếu được.
7. Phải **AI · Máy tính** hiển thị nhãn, reason, mốc xử lý, tuổi sensor/nhận trên PC và **Điểm mô hình**. Đây không phải xác suất va chạm đã hiệu chuẩn.
8. Hai view dùng cùng World, cảm biến đã phát, vị trí radar, scale và điều khiển thời gian. Zoom một bên đổi cả hai. Với dataset, xe vẽ từ **Oracle giả lập**, chỉ phục vụ hình ảnh; không tích phân IMU để suy ra vị trí. Chỉnh xe/chuyển làn bị khóa trong dataset replay để tránh hình ảnh khác cảm biến cố định. Về mô phỏng tổng hợp thì các thao tác xe cũ hoạt động trên cùng World; AI ở đó là chạy ngoài miền dataset và cần diễn giải thận trọng.
9. Pause/Resume dùng điều khiển chung. Sensor time dừng khi PAUSE; AI không biến kết quả cũ thành mới. AI stale nếu tuổi nhận PC >1 giây hoặc lệch sensor time >150 ms; dữ liệu thiếu được đánh UNKNOWN. Không tích backlog vô hạn: queue AI vào 256 batch, ra 512 kết quả; quá tải báo lỗi/dừng, không bỏ mẫu âm thầm. Worker cũ bị đóng khi reset; session ID cũ bị loại.
10. Sau hết phiên và ACK STOP, chọn **Mốc xem lại sau STOP**, bấm **Xem lại đồng bộ (không phát Serial)**. Hai view dùng cùng snapshot đã ghi, ghép RESULT/AI trong ±25 ms của cùng phiên. Thiếu một bên vẫn ghi thiếu; không dựng RESULT. Màn hình có nhãn XEM LẠI, không dùng tuổi wall-clock cũ như realtime. Snapshot giữ tối đa 5.000 mốc (khoảng 250 giây); lịch sử AI 1.000/RESULT 2.000 mốc, nên phiên dài hơn cần xem JSONL đã xuất.

Panel đối chiếu chỉ kết luận khi có kết quả cùng session, không UNKNOWN, dung sai **±25 ms**. Hiển thị cả `t_ms`, `ai_t_ms`, `delta_ms`, mức đồng ý từng bên. Không so đơn giản hai kết quả mới nhất. Dung sai này là ghép timestamp cảm biến, không phải đồng bộ đồng hồ PC–ESP32.

**Khác biệt mount đã biết:** dataset/AI đặt radar ngang ±0,25 m, dọc 0; bộ luật ESP32 hiện tính ngang ±0,4 m, dọc +0,65 m. View dataset dùng mount dataset cho cả hai hình. Không sửa firmware để làm AI trùng kết quả. AI phân bên theo `left = mount_offset - y*tan(angle)` và chọn track gần nhất trong vùng phía sau 40 m/ngang 7 m; luật ESP32 có vùng/định nghĩa HIGH khác oracle. Nhãn HIGH dataset có yếu tố tương lai, khác luật near+yaw/heading/hold.

## Harness và log

Đóng GUI/monitor đang giữ COM trước harness. Quét cổng, không mặc định COM5 nếu cắm bo khác:

```powershell
& tools/rideguard-simulator/.venv/Scripts/python.exe -m serial.tools.list_ports -v
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py replay --session RG10_03 --port COM5 --output .local/ai/my-board-replay
```

Không có bo thì bỏ `--port COM5`; harness vẫn chạy AI nhưng `esp32_results=0`. Harness chạy realtime 0,5×, kiểm ACK, không flash/backup/erase, đóng đúng cổng do nó mở khi kết thúc. Chọn output mới, không ghi đè bằng chứng cũ.

Log GUI mặc định `.local/simulator-logs/`; lỗi thao tác vẫn ở `app-errors-*.jsonl`. Log phiên có TX/RX, AI, COMMON_STREAM, AI_STREAM và COMPARISON. COMMON_STREAM là payload cảm biến bất biến sau cùng bước scheduler; AI_STREAM là checkpoint count/SHA do worker tự tính. Hai hash giống nhau chứng minh cùng payload đi vào hai nhánh trên host; trace `write`/sequence/diagnostic từ bo bổ sung bằng chứng UART, không được đánh đồng hash host với xác minh toàn bộ flash hoặc cảm biến thực. Không có labels/oracle trong đường sensor TX.

Model chỉ được load từ thư mục artifact của dự án dưới `.local/ai`, qua manifest SHA và schema/config/feature order. **Không có giao diện upload joblib/pickle tùy ý.** Hash không làm pickle bên ngoài trở nên an toàn: chỉ dùng artifact do pipeline tin cậy này tạo, không thay file/manifest bằng model nhận từ người khác.

## Kết quả và giới hạn

Xem [model card](model-card-synthetic-v1.md) và [báo cáo kiểm chứng](../testing/ai-comparison-2026-11-19.md). Test đạt chưa xác nhận an toàn thực địa. Không điều khiển HUD/rung sản phẩm bằng model này. Chưa có log thực đồng bộ, nhãn chuyên gia, đánh giá miền dữ liệu khác, hiệu chuẩn điểm mô hình, hoặc model chạy trên ESP32.
