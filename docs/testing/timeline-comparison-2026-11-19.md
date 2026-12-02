# Sensor Lab — timeline và nghiệm thu đủ 20 phiên test

Ngày **19/11/2026**. Giữ nguyên model, feature/inference, ngưỡng và source bộ luật; không gọi train/fit hoặc dùng test để tuning. Đọc git status, source và hướng dẫn hiện có; không tìm thấy AGENTS.md trong repository/các thư mục tổ tiên đã kiểm tra. Giữ các thay đổi sẵn có, không push/deploy, không nạp/backup/erase firmware hoặc sửa backend/mobile.

## Phần giao diện đã hoàn tất

Timeline có nhóm trái/phải, mỗi nhóm gồm **ESP32 / AI / Nhãn tham chiếu / Khác nhau**, căn chung timestamp. Ghi rõ NONE/MONITOR/HIGH và thiếu/UNKNOWN/không nhãn. Dải bất đồng không được gọi là lỗi hay accuracy. Có tooltip, cursor, chọn đoạn và nút trước/sau/nhảy; chỉ nhảy sau STOP/ACK, dùng snapshot đã ghi, không gửi Serial hoặc tính lại AI.

Tổng kết từng nguồn/bên: HIGH đầu theo timestamp quan sát và lưới, tổng thời gian HIGH, thời gian thiếu. Với labels: độ phủ chung, HIGH thiếu kết quả, FN/FP HIGH và macro-F1 chấm với nhãn; không chấm đuôi thiếu nhãn hoặc biến UNKNOWN thành NONE. Đổi nguồn xóa view/kết quả so sánh cũ, không xóa log.

Chi tiết cách dùng và định nghĩa: [hướng dẫn timeline](../ai/so-sanh-timeline.md).

## Toàn bộ test split đã chạy trên bo thật

Đúng 20 phiên `split=test` trong sessions.json, theo thứ tự đã chốt: **RG10_00..RG10_09 và RG11_00..RG11_09**. Không chọn lại phiên theo kết quả. Cổng được quét là **COM5 / CP210x 10C4:EA60**, baud **921600**, replay **0,5×**, giữ đủ IMU 200 Hz/radar 65 ms. Mỗi phiên đều có ACK SESSION_START đúng session trước dữ liệu và RESULT thật. Không chỉ chạy bản luật offline rồi gọi là ESP32.

Suite PASS **20/20**, thời lượng wall **1.026,284 giây (~17 phút 6 giây)**; mỗi phiên sensor span 23,995 giây. Tổng **110.800 sự kiện** (96.000 IMU +14.800 frame radar), **9.600 dự đoán AI**, **9.674 RESULT ESP32**. Trace mỗi phiên xác nhận ghi đủ số bản tin cảm biến; host/AI/expected payload SHA khớp; parser errors tối đa **0**. Đây là test replay CSV xuống bo, không phải cảm biến thật.

Gap RESULT trên PC lớn nhất trong cả suite khoảng **297 ms**. Không trừ đồng hồ PC–ESP32, không tuyên bố lỗi 1,3 giây đã hết ở mọi điều kiện. Định danh firmware qua handshake ứng dụng; chưa xác minh binary flash SHA trên bo.

Các hash trước/sau của **9 file model/config/feature/inference/offline-rule/firmware** khớp hoàn toàn. Model SHA giữ `55b0f114aab6890a0f40b29dd5f9ea89650163b8d03613a619b985df7a7837fa`. Cả 20 TX START gửi cùng bộ tham số: yaw 2 độ/s, confirm 200 ms, hold 350 ms, near 18 m, stale 260 ms. Kiểm **727 file dataset** khớp fingerprint của model đã đóng băng, không thay dữ liệu/nhãn.

## Chấm với labels — không dùng mức đồng ý làm accuracy

Định nghĩa được chốt trong code reporting trước khi tổng hợp: lưới 50 ms, quan sát trong **[t−25,t+25) ms**, không nội suy qua gap; bỏ ô cuối không đủ 50 ms. Không đếm lặp heartbeat cùng sensor timestamp, bỏ PAUSE/session cũ. Các mốc có nhãn sau warm-up 1 giây và **cả hai nguồn hợp lệ** tạo mask chung. Đây là mốc×bên, không phải số đợt hay số phiên.

- Có nhãn sau warm-up: **16.400 mốc×bên**. Chấm chung được **15.770 (96,1585%)**; ESP32 thiếu **630** mốc, AI thiếu **0** tại phần có nhãn sau warm-up. HIGH có nhãn nhưng thiếu kết quả: **0 ở cả hai**. Các mốc thiếu vẫn được xuất, không tự gán NONE hoặc lặng lẽ tính là đúng.
- HIGH support trên mask chung: **413** (trái 280, phải 133).
- **ESP32 thật:** macro-F1 **0,856085**; HIGH precision **0,995025**, recall **0,484262**, F1 **0,651466**. Bỏ sót HIGH **213 mốc**, báo HIGH nhầm **1 mốc**. Trái FN147/FP1; phải FN66/FP0.
- **AI PC:** macro-F1 **0,900891**; HIGH precision **0,906452**, recall **0,680387**, F1 **0,777317**. Bỏ sót HIGH **132 mốc**, báo HIGH nhầm **29 mốc**. Trái FN89/FP21; phải FN43/FP8.

Ma trận hàng nhãn/cột dự đoán, thứ tự NONE/MONITOR/HIGH:

```text
ESP32 [[12251,    0,   0],
       [  305, 2800,   1],
       [  123,   90, 200]]

AI    [[12251,    0,   0],
       [  297, 2780,  29],
       [  115,   17, 281]]
```

Trên toàn timeline (kể cả đuôi không có nhãn) có **109/17.664 mốc×bên bất đồng** khi đủ hai kết quả. **Không dùng tỷ lệ này làm độ chính xác**: hai bên có thể cùng sai và phần đuôi không có label. FN/FP ở trên là số **mốc**, không được gọi là số đợt hoặc so trực tiếp với event count trong model card cũ.

**Kết luận:** AI có macro-F1/recall HIGH cao hơn trên mask chung của bộ giả lập này, nhưng báo HIGH nhầm nhiều hơn (29 so với 1) và precision HIGH thấp hơn. **Chưa đủ bằng chứng kết luận AI tốt hơn tổng thể hoặc ngoài thực tế.** Không có tiêu chí chi phí sai sót/nghiệm thu an toàn đã thống nhất để gộp trade-off thành một thứ hạng sản phẩm. Nhãn HIGH là proxy chồng vùng bao trong tương lai; mount/vùng luật khác dataset vẫn giữ nguyên và được công bố trong model card. Không chỉnh ngưỡng theo các con số này.

## HIGH đầu, thời lượng và xuất báo cáo

[Kết quả chi tiết đủ 20 phiên](timeline-results-20-2026-11-19.md) lưu trong Git dạng Markdown nhỏ, gồm HIGH đầu/tổng HIGH/thiếu của từng bên và nguồn. Không ghép clocks 0..24 giây của nhiều phiên thành một HIGH đầu chung.

Ví dụ **RG10_03, trái**: ESP32 HIGH đầu quan sát **5,440 s** (lưới 5,45 s), tổng **1,65 s**; AI đầu **5,000 s**, tổng **2,70 s**. Phải chưa quan sát HIGH ở cả hai. Đây là tổng các ô 50 ms được bao phủ, không phải duration đo liên tục dưới độ phân giải đó; thiếu/UNKNOWN không bị kéo thành HIGH.

Raw evidence: `.local/ai/timeline-test-suite-2026-11-19/` có plan/progress/hash, log TX/RX/AI và timing/summary từng phiên. Report đầy đủ: **`.local/ai/timeline-comparison-2026-11-19-final/`**, gồm:

- `report.md`, `report.json`: tổng hợp, từng phiên, từng bên, confusion matrix/precision/recall/F1/coverage.
- `session-summary.csv`: 80 dòng nguồn×bên×phiên, HIGH đầu/thời lượng/độ phủ/FN/FP/support.
- `all-aligned.csv`: mọi mốc/bên, hai nguồn, label, timestamp gốc và cờ hợp lệ/bất đồng.
- Mỗi session: `aligned.csv`, `comparison.json`, `disagreements.csv` để nhảy/đối chiếu đoạn.

Giữ report lần đầu tại `.local/ai/timeline-comparison-2026-11-19/`. Bản `-final` chỉ đổi cách hiển thị “chưa quan sát” thay cho `None ms` trong Markdown; không đổi dữ liệu, mask chấm hoặc metric. Dataset, model, raw CSV/JSONL/ảnh/report lớn vẫn ngoài Git mặc định.

## Kiểm thử giao diện/code và giới hạn

- **141 test simulator +20 test AI/reporting PASS**, 0 failure/skipped ở lượt cuối. Test mới kiểm alignment biên nửa mở, gap, censored tail, heartbeat, session cũ, hai bên cùng sai, thời lượng không hold qua gap, chỉ jump sau STOP, không gửi Serial khi review, complete/frozen suite guard và export 80 dòng summary.
- Một test đầu phát hiện heartbeat UNKNOWN một bên có thể ghi đè HIGH hợp lệ cùng timestamp; đã sửa chọn quan sát nhiều bên hợp lệ hơn, giữ assertion và chạy lại. Một fixture Qt thiếu thuộc tính thời gian đã làm modal chờ; chỉ dừng tiến trình pytest của nhiệm vụ đó, bổ sung fixture đầy đủ và fail test khi xuất hiện modal ngoài dự kiến. Không tác động runner Serial hoặc dịch vụ khác.
- Render Qt **offscreen** từ log RG10_03 thật, kiểm trực quan ở **1880×997**: timeline/nhãn/bất đồng, nhảy đoạn, nguồn đèn và tổng kết. Ảnh `.local/ai/timeline-render/timeline-final.png`; script local `.local/timeline-render-2026-11-19.py`. Đây là dựng lại từ log để kiểm UI, không phải thêm một lượt bo hoặc native GUI thao tác tay. Labels/oracle chỉ ở đường reporting/hiển thị.
- Contract checker, `git diff --check` và whitespace/link file mới đạt. Không chạy lại backend/mobile suite vì không sửa chúng.
- Runner/worker/COM do nhiệm vụ tạo đã kết thúc; không dừng PostgreSQL, xóa volume/backup hay sửa flash. Chưa có cảm biến thực, calibrated collision probability hoặc bằng chứng an toàn sản phẩm; chưa có kiểm tra native GUI tay trong lượt này.

Lệnh đã chạy, PowerShell từ gốc repo:

```powershell
& tools/rideguard-simulator/.venv/Scripts/python.exe -m serial.tools.list_ports -v
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py test-suite --port COM5 --output .local/ai/timeline-test-suite-2026-11-19
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py compare-suite --input .local/ai/timeline-test-suite-2026-11-19 --output .local/ai/timeline-comparison-2026-11-19-final
& ai/.venv/Scripts/python.exe -m pytest ai/tests -q
Push-Location tools/rideguard-simulator
try { .venv/Scripts/python.exe -m pytest -q } finally { Pop-Location }
& tools/rideguard-simulator/.venv/Scripts/python.exe -X utf8 .local/timeline-render-2026-11-19.py
& scripts/.venv/Scripts/python.exe scripts/check_contracts.py
git diff --check
```
