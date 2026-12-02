# Sensor Lab — hướng dẫn và chẩn đoán lỗi IMU

Ngày thực hiện: 18/11/2026. Phạm vi: hướng dẫn desktop, lỗi nhập CSV và lỗi kiểm tra trước khi phát. Không sửa bộ luật/ngưỡng cảnh báo, dữ liệu CSV gốc, BLE, backend hoặc mobile. Không mở Serial, backup, nạp hoặc erase firmware trong lượt này.

## Hướng dẫn sử dụng

[Hướng dẫn chính](../../tools/HUONG-DAN.md) đã bổ sung cách mở app từ gốc repo hoặc thư mục tool, điều kiện firmware/baud, START/ACK, thử offline, thứ tự nhập radar và IMU, profile/đơn vị, ý nghĩa các ô input, thao tác PAUSE và vị trí log. Hướng dẫn phân biệt dữ liệu mô phỏng, nguồn ghép thử nghiệm và RESULT thật từ ESP32.

`64.985 ms` trong nhãn tóm tắt của file tham chiếu 14 mẫu là **thời lượng dữ liệu đã nhập**, không phải thông báo lỗi. Chưa có file/log lỗi cụ thể của người dùng trong lượt này nên chưa kết luận nguyên nhân trường hợp đang gặp.

## Thay đổi chẩn đoán

- Khi nhập thất bại hoặc START bị từ chối, hộp thoại hiện nguyên nhân; phần chi tiết chứa cấu hình và traceback. Panel log đồng thời hiện lỗi và đường dẫn log.
- Lưu JSONL riêng vào `.local/simulator-logs/app-errors-<ngày-giờ>-<id>.jsonl`, kể cả khi chưa START hoặc chưa kết nối ESP32. Nếu ghi log thất bại, giữ chi tiết trong hộp thoại và báo lỗi ghi riêng.
- Importer chỉ rõ dòng/cột gốc, kể cả sau dòng trống/comment, cho lỗi số và RAW/đơn vị; lỗi header hiển thị cột đang có và schema yêu cầu. Không sửa dữ liệu để bỏ qua validation.
- `IMU_TIMESTAMP_MS_COLLISION` nêu hai mẫu, timestamp µs và ms sau offset, chênh lệch mẫu. Giảm tốc độ phát không sửa được hai timestamp nguồn bị floor về cùng ms.
- `IMU_TIMESTAMP_RANGE` chỉ rõ mẫu và offset ngoài miền giao thức; `IMU_TIMESTAMP_ORDER` chỉ rõ timestamp trùng/giảm.
- `SERIAL_BUDGET` nêu B/s ước tính, giới hạn, baud, tốc độ và chu kỳ mẫu; phân biệt vượt băng thông với CSV sai định dạng. Không tự đổi baud hoặc bỏ mẫu.

Các giới hạn và quy tắc xử lý vẫn giữ nguyên; lượt này cải thiện thông tin lỗi, không nới điều kiện chấp nhận dữ liệu.

## Kiểm chứng thực tế

PowerShell từ gốc repository:

```powershell
Push-Location tools/rideguard-simulator
try {
    .venv/Scripts/python.exe -m pytest -q
} finally { Pop-Location }
git diff --check
```

Kết quả lượt cuối: **133 passed, 0 failed, 0 skipped**. Log test lưu tại `.local/imu-error-tests-2026-11-18.log`. Các test Qt chạy offscreen, chặn thao tác mở modal để kiểm tra nội dung hộp thoại; đây không phải lượt nghiệm thu bằng trình duyệt hoặc thao tác GUI Windows thủ công.

Năm test mới kiểm tra: lỗi header được lưu trước START và có đường dẫn file/profile/traceback; timestamp tăng 500 µs gây trùng ms được giải thích với số mẫu/giá trị; lỗi số và RAW/đơn vị giữ số dòng sau comment; lỗi ghi log vẫn giữ chi tiết trên màn hình. Các test hiện có về CSV, replay, Serial và luật cảnh báo tiếp tục đạt. Không đổi assertion để che lỗi.

`git diff --check` đạt; kiểm tra bổ sung whitespace và link tài liệu cho các file mới vì phần lớn tool đang là file untracked. Giữ các thay đổi sẵn có của workspace; không commit/push/deploy.

## Giới hạn

Không chạy lại ESP32, không đo lại RESULT/ACK hoặc xác nhận firmware trên bo trong lượt này. Bằng chứng phần cứng trước đó nằm trong [báo cáo IMU 14 cột](imu14-2026-11-18.md); không dùng kết quả test PC mới để tuyên bố lỗi khoảng trống RESULT đã hết. Nếu file người dùng vẫn lỗi, xem thông báo cùng mã lỗi và file JSONL mới để xác định nguyên nhân chính xác.
