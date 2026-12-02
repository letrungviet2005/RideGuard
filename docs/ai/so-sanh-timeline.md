# Đọc timeline và nghiệm thu so sánh ESP32 / AI

Cập nhật **19/11/2026**. Phần này chỉ thêm trực quan hóa/chấm kết quả, **không train lại model, đổi feature hoặc ngưỡng bộ luật**. Kết luận phải dựa trên nhãn tham chiếu và độ phủ; hai bên đồng ý không chứng minh cả hai đúng.

## Thao tác trong Sensor Lab

Từ gốc repo:

```powershell
.\scripts\run-simulator.ps1
```

1. Bật **So sánh Bộ luật / AI**, chọn dataset session, bấm nạp session, giữ 0,5×. Kết nối đúng cổng ở 921600, START phải ACK. Không có bo vẫn thấy AI; dòng ESP32 để thiếu/UNKNOWN, không dựng dữ liệu luật.
2. Khu **SO SÁNH THEO THỜI GIAN CẢM BIẾN** ở dưới hai view có từng nhóm Trái/Phải: ESP32, AI, Nhãn tham chiếu và Khác nhau. Các dòng dùng cùng trục thời gian cảm biến; không so đồng hồ PC với ESP32.
3. Xám NONE, vàng MONITOR, đỏ HIGH. Tím/gạch là thiếu hoặc UNKNOWN; trên dòng tham chiếu còn có nghĩa không có label. Dải hồng chỉ nói **bất đồng**, không nói bên nào sai. Di chuột để xem mốc và các mức cụ thể.
4. Trong lúc RUNNING/PAUSE, nút nhảy bị khóa. Sau **STOP và ACK**, chọn một đoạn trong dropdown rồi bấm **Nhảy tới đoạn đã chọn**, hoặc **Đoạn trước / Đoạn sau**. Có thể bấm một mốc trên timeline. Hai view nhảy về cùng snapshot đã ghi; không phát Serial, không chạy lại inference. Cursor trắng chỉ mốc xem lại.
5. Ô tổng kết ghi HIGH đầu (timestamp quan sát gốc và mốc lưới), tổng HIGH và thời gian chưa có kết quả cho mỗi nguồn/mỗi bên. Nếu chưa quan sát HIGH thì ghi như vậy, không kết luận không bao giờ cảnh báo khi còn đoạn thiếu.
6. Với dataset có labels, tổng kết ghi số mốc chung hợp lệ, **bỏ sót HIGH** và **báo HIGH nhầm** của từng nguồn, macro-F1 so với nhãn. Không có labels hoặc chưa có mốc chung hợp lệ thì không báo accuracy. Label chỉ được đọc trong đường UI/reporting, không đi vào feature/Serial.
7. **Xuất log TX/RX + cấu hình** xuất JSONL như cũ và thêm thư mục `<tên-log>.comparison/` có `aligned.csv`, `comparison.json`, `disagreements.csv`. Không chia sẻ file log/model như bằng chứng cảm biến thật: đây là replay dữ liệu giả lập.

Đổi source hoặc reset phải phân biệt với xem lại. Lịch sử UI giữ có giới hạn như [hướng dẫn AI](sensor-lab.md); báo cáo batch dùng toàn bộ JSONL, không bị giới hạn deque của UI.

## Quy tắc căn chỉnh và tính thời lượng

Timeline lấy ô **50 ms** tại mốc bắt đầu t. Chọn quan sát gần nhất trong **[t−25,t+25) ms**, ưu tiên mốc sớm khi hòa. Biên nửa mở tránh một quan sát đúng giữa hai mốc bị đếm hai lần. Không nội suy hoặc giữ HIGH qua một khoảng không có quan sát gần. Phần cuối không đủ ô 50 ms bị bỏ; tổng thời lượng là thời lượng trên lưới được bao phủ, không phải đo liên tục chính xác dưới 50 ms. Sai lệch căn timestamp hiển thị riêng trong file CSV.

Heartbeat cùng sensor timestamp được gộp, ưu tiên quan sát có dữ liệu hợp lệ hơn heartbeat báo stale/STOP sau đó; không tăng thời lượng chỉ vì bo phát lặp. Bỏ bản tin PAUSE và session khác; UNKNOWN/sensor invalid giữ là thiếu. Dữ liệu xem lại luôn được đánh dấu lịch sử, không biến heartbeat cũ thành mẫu mới trong UI realtime.

Một đoạn bất đồng là chuỗi ô liên tiếp **cùng bên**, ESP32 và AI đều có mức hợp lệ nhưng khác nhau. Gap/UNKNOWN/ngừng bất đồng tách đoạn. HIGH đầu/tổng HIGH tính độc lập cho từng nguồn và bên; vẫn có thể tổng kết một nguồn dù nguồn kia thiếu, nhưng không chấm chung các mốc đó.

Chấm nhãn chỉ tại đúng mốc labels.csv, sau warm-up 1 giây, có **cả hai** dự đoán hợp lệ. Không forward-fill label hoặc tự gán NONE cho đuôi sau 21,45 giây. Xuất số mốc có nhãn nhưng bị thiếu kết quả, kể cả số mốc HIGH bị thiếu, để tránh giấu phần không chấm được.

- Bỏ sót HIGH (FN): nhãn HIGH, dự đoán NONE/MONITOR tại mốc hợp lệ.
- Báo HIGH nhầm (FP): nhãn NONE/MONITOR, dự đoán HIGH tại mốc hợp lệ.
- Cùng HIGH trong khi nhãn NONE: cả hai cùng sai, dù không có bất đồng.
- F1/precision/recall/confusion matrix dùng nhãn độc lập; **disagreement/comparable không phải accuracy**.

Đây là phép đếm theo **mốc**, không phải theo đợt. Nếu đọc kết quả theo đợt trong model card trước, không gộp hoặc so trực tiếp số đợt với số mốc.

## Chạy toàn bộ split test đóng băng

Quét cổng trước; COM5 dưới đây chỉ là cổng đã phát hiện trong lượt ghi nhận. Đóng GUI/monitor đang giữ cổng, không tự nạp firmware nếu START không ACK.

```powershell
& tools/rideguard-simulator/.venv/Scripts/python.exe -m serial.tools.list_ports -v
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py test-suite --port COM5 --output .local/ai/my-frozen-test-suite
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py compare-suite --input .local/ai/my-frozen-test-suite --output .local/ai/my-frozen-comparison
```

Lệnh đầu chạy đúng 20 session `split=test` từ sessions.json, không chọn phiên có điểm đẹp. Mỗi phiên khoảng 51 giây wall ở 0,5× (gồm handshake/drain); toàn bộ khoảng 17 phút. Có `plan.json`, `progress.json`, thư mục raw evidence từng phiên. Dừng khi có lỗi; không coi suite chưa đủ là đạt. Output phải là thư mục mới để giữ bằng chứng cũ.

Model, config, feature/inference, bản luật offline và source firmware được hash trước/sau, kiểm giữa các phiên. Lệnh không gọi train/fit, không chọn threshold hoặc upload firmware. `compare-suite` chỉ đọc log, từ chối suite thiếu phiên/khác plan/hash, thiếu RESULT, parser lỗi, thiếu write hoặc host/AI stream hash không khớp.

Output báo cáo:

- `report.md`, `report.json`: tổng hợp và chi tiết mỗi phiên, chấm với nhãn trên cùng mask; không trộn clocks 0..24 giây của 20 phiên để tính một HIGH đầu giả.
- `session-summary.csv`: 80 dòng nguồn×bên×phiên, HIGH đầu/thời lượng/độ phủ/FN/FP/precision/recall.
- `all-aligned.csv`: từng mốc, bên, mức ESP32/AI/label, timestamp quan sát, trạng thái hợp lệ/bất đồng.
- Mỗi session có `aligned.csv`, `comparison.json`, `disagreements.csv` riêng.

Xem [báo cáo lượt 20 phiên](../testing/timeline-comparison-2026-11-19.md). Không train/chỉnh ngưỡng dựa trên test này để tạo khác biệt. Kết quả chỉ trên Synthetic v1, nhãn HIGH là proxy hình học tương lai; chưa là bằng chứng AI tốt hơn tổng thể hoặc dùng được ngoài đường.
