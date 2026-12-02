# Sensor Lab — train AI PC và so sánh ESP32

Thực hiện **19/11/2026**, workspace RideGuard hiện tại. Đã đọc hướng dẫn/source simulator, báo cáo 18/11, README_VI/sessions/summary/metadata/generate/validate của dataset. Không tìm thấy AGENTS.md trong repository hoặc các thư mục tổ tiên đã kiểm tra. Git có nhiều thay đổi từ trước; giữ nguyên, không commit/push/deploy. Firmware, logger, BLE, backend/mobile và CSV nguồn không sửa trong lượt này.

## Đã triển khai

- Pipeline sensor-only → immutable Event → causal feature chung batch/online → model PC. Entry `ai/sensor_lab.py`, config tương đối `ai/configs/sensor-lab.json`, dependency riêng `ai/requirements-training.txt`, code dùng chung `tools/rideguard-simulator/rideguard_sim/ml/`.
- UI so sánh hai view cùng Session/World/clock/scale và điều khiển chung; giữ chế độ cũ. Phía ESP32 chỉ nhận RESULT thật; không nối bo thì UNKNOWN/chưa có kết quả. Phía AI nạp artifact tin cậy trong worker process, queue có giới hạn, guard lỗi/stale/reset, điểm mô hình và ghép timestamp ±25 ms. Có xem lại snapshot/kết quả đã ghi sau STOP, không phát lại xuống Serial.
- Adapter đọc IMU + cả frame/target radar, giữ OK/0 và bỏ truyền DROPPED; không suy ra frame rỗng từ việc thiếu target. Oracle chỉ vẽ và được ghi nhãn riêng, không vào feature/Serial.
- Dataset/model/cache/log đã ignore; code/config/docs vẫn là file theo dõi được. `git ls-files data/RideGuard_Synthetic_v1` không có file, `git check-ignore` xác nhận dataset/model bị ignore.

Hướng dẫn chi tiết và lệnh tái lập: [Sensor Lab AI](../ai/sensor-lab.md). Định nghĩa feature, kết quả và giới hạn: [model card](../ai/model-card-synthetic-v1.md).

## Dataset và huấn luyện thực sự đã chạy

`validate.py` PASS: **120 phiên**, 55.956 frame OK/0, 434 frame DROPPED; các phép kiểm RAW/unit, timestamp, frames/targets, split và censored tail đạt. Split 80/20/20 theo parameter_group, không chia lại cửa sổ. Kiểm SHA256SUMS của 727 file: 726 khớp; **chỉ validation_report.json khác vì chính validator đã ghi lại báo cáo**. Toàn bộ CSV/metadata/generate/README/manifest nguồn giữ nguyên hash.

Đã thử 7 model/config nhỏ, seed 20261119; chọn bằng validation và đóng băng artifact trước khi mở feature/label test. Chọn **Random Forest 48 cây, depth 10, leaf 10, class_weight=None** theo macro-F1 +0,25×HIGH recall −0,02×false HIGH episodes/side-minute. Không tuning tiếp sau xem test.

- Validation: macro-F1 **0,8976**, HIGH precision/recall/F1 **0,8837 / 0,6768 / 0,7666**. Bắt 6/8 đợt HIGH; 9 đợt HIGH sai.
- Test: macro-F1 **0,9013**, HIGH precision/recall/F1 **0,9065 / 0,6804 / 0,7773**. Bắt 6/8 đợt HIGH; 8 đợt HIGH sai (0,5581/side-minute).
- Mỗi split đánh giá 16.400 hàng READY, 800 warm-up UNKNOWN (coverage 95,3488%). Có báo cáo từng lớp/confusion matrix/phiên/kịch bản/pha và prediction theo timestamp/side.
- Bản luật **offline** trên cùng timestamp/nhãn/mask: macro-F1 validation 0,8475, test 0,8550; không gọi đây là toàn bộ bộ luật chạy trên bo.
- Trước khi bắt đầu chuyển hướng: HIGH recall 0 trên 12 hàng validation/9 hàng test; không thêm tương lai vào đầu vào để cải thiện điểm.

Lượt train đầu dừng ở báo cáo validation vì timestamp CSV còn là chuỗi trong phép tính event; chưa đánh giá test. Đã sửa parse int và giữ thư mục partial tại `.local/ai/synthetic-v1-attempt1`. Lượt train hoàn tất mất khoảng **50,812 giây**. Sau đó sửa riêng cách báo đầu đợt sớm và nhóm `no_maneuver`, evaluate lại **cùng model đóng băng** vào `reevaluation-2026-11-19-r2`; không đổi feature, model hay tiêu chí chọn. Các số event timing/phase cuối lấy từ báo cáo reevaluation này.

Artifact `.local/ai/synthetic-v1/model.joblib` (**1.547.595 byte**), SHA-256 `55b0f114aab6890a0f40b29dd5f9ea89650163b8d03613a619b985df7a7837fa`. Kèm config/schema/dependency/class map, fingerprint từng file, split, leaderboard đóng băng và prediction CSV. Chỉ load artifact tin cậy do dự án tạo, không nhận file pickle tùy ý.

## Kiểm chứng ESP32 thật — không nạp firmware

Quét cổng thấy **COM5 — Silicon Labs CP210x, VID:PID 10C4:EA60**. Kết nối 921600; ACK SESSION_START đúng phiên/seq trước dữ liệu, có RESULT/diagnostic của giao thức simulator. Chỉ xác nhận firmware qua giao thức ứng dụng; **không đọc flash/chip để xác minh binary SHA**. Không upload/backup/erase hoặc yêu cầu BOOT/EN trong lượt này.

Lượt đầu adapter thiếu trường `timestamp_ms` ngoài envelope `t_ms`; bo ACK START rồi trả `IMU_TIMESTAMP`, không coi đạt. Đã sửa adapter tái tạo timestamp_ms từ timestamp µs chia hết 1000, giữ nguyên dữ liệu, model và firmware; thêm assertion regression cho trường này. Log thất bại giữ tại `.local/ai/acceptance-2026-11-19/`.

**Harness test RG10_03**, 24 giây danh nghĩa / sensor span 23,995 giây, tốc độ 0,5×, wall khoảng **48,516 giây**:

- 4.800 IMU +740 frame radar = **5.540** sự kiện; 510 frame OK/0 thật, không có DROPPED ở phiên này.
- 480 dự đoán AI, **484 RESULT ESP32**, 459 mốc ghép hợp lệ, **22 mốc khác nhau ít nhất một bên**. Khác biệt không phải accuracy vì đoạn đuôi không có oracle label; không đổi model từ việc xem các khác biệt này.
- Gap RESULT trên PC: p50 **94 ms**, p95 **110 ms**, max **125 ms**. AI inference PC p50 **4,831 ms**, p95 **5,390 ms**, max **21,438 ms** (bao gồm feature/predict/proba tại mốc).
- Hash expected/host/AI cùng `5c4eb2980dadd3243ae73da172eb511aa2d49c81b471311425f0c7f091bd9c59`.
- Bằng chứng: `.local/ai/acceptance-2026-11-19-r2/` có TX/RX/AI/COMPARISON JSONL và summary. Lượt này chưa ghi trace write ra file; không coi riêng hash host là bằng chứng mọi byte được xử lý trên bo.

**Qt + worker process + bo thật**, cùng RG10_03, tự động chạy UI **offscreen** qua một phiên đầy đủ, có PAUSE/RESUME rồi STOP:

- Worker độc lập báo **5.540** sự kiện và SHA trùng host; 480 dự đoán, **491 RESULT**, 459 mốc ghép. Queue vào AI peak **93/256**.
- 2.585 lần callback monitor; gap callback tối đa **78 ms** trong lượt đo. Đây là phép đo responsiveness Qt, không phải benchmark mọi máy.
- ESP32 diagnostic cuối: IMU seq **4800**, LEFT **370**, RIGHT **370**; `rx_lines=5543` (5.540 sensor +PAUSE/RESUME/STOP), `parser_errors=0`.
- Xem lại mốc 8 giây sau STOP ghép RESULT **8010 ms** với AI **8000 ms**, không gửi Serial khi review. Hai view cùng World/scale/xe và khác nguồn đèn; thiếu kết quả không tô giả.
- Bằng chứng `.local/ai/qt-smoke-2026-11-19/`: JSONL, summary và ảnh. Offscreen không có font hệ thống mặc định; đã render ảnh đọc được bằng Segoe UI hệ thống để kiểm layout cuối ở **1880×980**, file `review-readable-final.png`. Ảnh cuối là dựng lại từ log thật để kiểm layout, không phải thêm một lượt bo. Chưa có nghiệm thu thao tác tay trên GUI Windows native trong lượt này.

**Harness validation RG09_03**, có dropout, không dùng để chỉnh model: wall **48,578 giây**, sensor 23,995 giây ở 0,5×:

- 4.800 IMU +732 frame radar = **5.532** sự kiện; **469 frame OK/0**, **8 DROPPED không truyền**.
- Expected/host/AI SHA cùng `0c3abd590c0b616eb3ddfd5fffa70768e4f372307b6078d8826e2a2b690a1816`.
- Trace ghi đủ **5.532 write cảm biến**, không mất trace; bo báo IMU seq4800, LEFT368, RIGHT364, parser errors tối đa **0**.
- **483 RESULT**, 480 AI, 459 mốc ghép, 19 mốc khác nhau. Gap PC p50 **94 ms**, p95 **110 ms**, max **203 ms**. AI inference p50 **4,843 ms**, p95 **5,630 ms**, max **15,611 ms**.
- Bằng chứng `.local/ai/dropout-acceptance-2026-11-19/` gồm JSONL session, `timing.jsonl` và summary. Summary lượt này lưu parser_errors dạng danh sách; harness hiện tại rút gọn thành parser_errors_max cho lượt sau, không thay bằng chứng đã đo.

Không trừ đồng hồ PC với ESP32. Gap/latency PC ở trên dùng đồng hồ PC; ghép kết quả theo session/sensor timestamp. Không kết luận khoảng trống RESULT 1,3 giây hết trong mọi tình huống chỉ từ các phiên này. Đây là phát cảm biến giả lập xuống bo, chưa chứng minh radar/IMU thật hoặc cảnh báo sản phẩm.

## Test PC và kiểm tra repository

Lượt cuối:

- Simulator: **136 passed, 0 failed, 0 skipped**, gồm toàn bộ 133 test trước và ba test Qt mới.
- AI/foundation: **15 passed, 0 failed, 0 skipped** trong venv riêng, có dataset và model thật cục bộ; không chỉ mock predict.
- Kiểm split/parameter group; causal prefix và feature/prediction batch–incremental; inference không mở labels/oracle; timestamp_ms đúng envelope; track ID không là feature và không nối radar bằng ID; warm-up/stale UNKNOWN; hash/count chung; pause/reset; session cũ không được match; model thiếu/hỏng/sai schema không fallback NONE; bounded queue; worker thật đóng sạch.
- Qt regression: một Session cho hai view, offline không dựng ESP32; dataset clock/khóa sửa xe; review không gửi hoặc tính lại model. Qt test offscreen, không gọi đây là browser/GUI Windows native acceptance.
- Contract checker, `git diff --check`, link/whitespace file mới được kiểm tra riêng. Không chạy backend/mobile suite vì không sửa chúng.
- Hash **19 file firmware/source/config** được liệt kê trong manifest nạp tay 18/11 vẫn khớp, gồm sim_rules/sim_state/sim_input, logger, navigation và environment. Không build/nạp lại firmware trong lượt này.

Lệnh PowerShell đã dùng từ gốc repo (log stdout/stderr lưu trong `.local/`):

```powershell
git status --short
& ai/.venv/Scripts/python.exe -m pip install -r ai/requirements-training.txt
& ai/.venv/Scripts/python.exe -X utf8 data/RideGuard_Synthetic_v1/validate.py
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py train
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py features --split train --output .local/ai/features-2026-11-19
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py evaluate --output .local/ai/reevaluation-2026-11-19-r2
& tools/rideguard-simulator/.venv/Scripts/python.exe -m serial.tools.list_ports -v
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py replay --session RG10_03 --port COM5 --output .local/ai/acceptance-2026-11-19-r2
& tools/rideguard-simulator/.venv/Scripts/python.exe -X utf8 .local/gui-ai-smoke-2026-11-19.py
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py replay --session RG09_03 --port COM5 --output .local/ai/dropout-acceptance-2026-11-19
& ai/.venv/Scripts/python.exe -m pytest ai/tests -q
Push-Location tools/rideguard-simulator
try { .venv/Scripts/python.exe -m pytest -q } finally { Pop-Location }
& scripts/.venv/Scripts/python.exe scripts/check_contracts.py
git diff --check
```

Script Qt smoke là bằng chứng local ngoài Git; hành vi chính có regression test trong Git. Các harness/worker do lượt này tạo đã kết thúc và đóng COM; không dừng dịch vụ khác. Dataset/report/model không tự commit.

## Phần còn thiếu

Chưa có model trên ESP32, cảm biến thật, calibrated collision probability, test miền dữ liệu khác, tải lâu dài ở mọi tốc độ/phiên dài hoặc native GUI thao tác tay. Chưa có parity bit-for-bit bản luật offline/C++; không coi điểm offline là điểm toàn bộ firmware trên 20 phiên test. Mount/vùng nhãn/luật khác nhau đã công bố; không đổi luật để giảm bất đồng.

AI còn nhiều false alert và bỏ lỡ, đặc biệt HIGH trước tín hiệu chuyển hướng. Bước tiếp theo là dữ liệu thực đồng bộ, nhãn độc lập và holdout mới trước khi tuning tiếp. Không triển khai model này như thành phần cảnh báo an toàn của sản phẩm.
