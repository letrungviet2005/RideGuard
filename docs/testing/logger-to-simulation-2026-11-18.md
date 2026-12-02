# Chuyển logger sang sensor_simulation — 18/11/2026

**Cập nhật cuối: đã dừng chuyển đổi tự động theo yêu cầu người dùng.** Không tiếp tục backup/upload. Đã xác nhận không còn tiến trình đọc và COM5 mở độc quyền được rồi đóng. Backup toàn flash chưa đạt; chưa nạp. Các đoạn “đang thực hiện/chờ” phía dưới là lịch sử của lần thử, không phải tiến trình đang chạy. Bộ firmware và hướng dẫn nạp tay được bàn giao tại [manual-firmware-2026-11-18.md](manual-firmware-2026-11-18.md). Không xóa backup/partial.

## Phạm vi và nhận diện

Chuyển ESP32 hiện có sang bộ xử lý mô phỏng để nghiệm thu warning từ cảm biến tổng hợp và CSV. Không sửa bộ luật, backend/mobile, dữ liệu gốc hoặc BLE. Không push/deploy.

Đã kiểm tra git status và AGENTS.md (không tìm thấy trong repository/các thư mục tổ tiên). Giữ các thay đổi có sẵn, bao gồm luật có `heading_deg` hiện tại; không coi firmware mới build đồng nhất với mọi binary lịch sử ngày 17/11.

- Inventory: COM5, Silicon Labs CP210x, VID 10c4/PID ea60, USB serial 0001.
- Chương trình trước chuyển đổi: banner `# LD2417 USB logger san sang`, đọc được ở **460800 baud** sau reset. Không suy ra logger này trùng source logger trong repository.
- Bootloader nhận diện: ESP32-D0WD-V3 revision 3.1; MAC `88:13:bf:24:e1:08`; flash ID `0x164068`, dung lượng **4 MB (4194304 byte)**.
- Không phát hiện chương trình Python/Serial monitor khác giữ cổng; các phiên đọc xác minh do nhiệm vụ này tạo đều đóng trước khi thao tác flash. Không đóng IDE hoặc dịch vụ khác.

## Sao lưu và bảo vệ trước khi nạp

Công cụ `tools/rideguard-simulator/backup_and_switch.py` tạo thư mục `.local/logger-backup-<ngày-giờ-múi-giờ>-<id>/` mới, không ghi đè bản cũ. `.local` được Git ignore.

Điều kiện cho phép ghi: nhận diện dung lượng từ flash ID → đọc đủ toàn flash → kiểm tra digest của esptool → lưu file và fsync → đọc lại file → so MD5 với **digest toàn flash trên bo** → lưu SHA-256, manifest và RESTORE.txt. Khi bất cứ bước nào lỗi, không chạy write_flash. Chỉ các manifest có `backup_verified: true` mới là backup đạt; thư mục của lần lỗi không được dùng để restore.

Các lần đầu chưa đạt: bulk read 460800 bị ngắt packet; tăng bộ đệm host và thử đọc sector vẫn không đạt, có lỗi `Read more than expected`. Các lần này không ghi flash. Đường được thử tiếp là stock esptool full read ở **115200**. Đây là tốc độ sao lưu/nạp, không đổi baud runtime 921600 và không phải cách sửa lỗi RESULT.

Lượt full stub read ở 115200 dừng tại khoảng 50%, lỗi `Corrupt data, expected 0x1000 bytes but received 0x10 bytes`. Lượt đọc ROM 64 byte/yêu cầu tiếp theo đi qua 20% rồi lỗi `Failed to read flash block (result FFFF)`. Chưa có bản nào đủ điều kiện nạp. Công cụ được bổ sung đọc vùng 4 KB bằng ROM (bên trong vẫn 64 byte/yêu cầu), thử lại tối đa 5 lần/vùng, lưu `.partial` để điều tra. File `.partial` không phải backup dùng khôi phục; chỉ `full-flash.bin` đã kiểm tra digest toàn chip mới được chấp nhận.

**Trạng thái sao lưu/nạp: đang thực hiện, sẽ cập nhật bằng manifest và log sau khi kết thúc.** Bản backup cũ `.local/esp32-com5-before-navigation-2026-11-17.bin` được giữ nguyên; không dùng nó thay cho logger hiện tại.

Lượt ROM theo vùng đã lưu **1421312 byte** vào `.local/logger-backup-20261118-181242+0700-f745a2a6/read-in-progress.partial`, sau đó dừng vì packet 63 byte bị ngắt và resync gặp byte đầu `0xFF`. Chưa đủ 4194304 byte; `backup_verified`/`flashed` vẫn false. Chưa xác định nguyên nhân vật lý của lỗi Serial. Cần tránh thiết bị khác dùng chung TX0/RX0 trong khi thao tác; không suy đoán chắc chắn do dây/cáp/driver.

Công cụ có `--resume <thư-mục>` cho lần chưa đạt: kiểm MAC đúng bo và MD5 của toàn phần prefix đối chiếu flash hiện tại trước khi đọc tiếp. Không cho resume bản đã verified/flashed hoặc ghi đè `full-flash.bin`. Sau khi nối phần còn thiếu vẫn bắt buộc kiểm digest của **toàn 4 MB** trước nạp; prefix khớp không thay thế điều kiện đó.

## Build, thao tác và khôi phục

Build `sensor_simulation` thành công. Tạo mapping R: tạm cho workspace vì toolchain PlatformIO sử dụng đường dẫn không có khoảng trắng. Không thay source/threshold để build.

Các lệnh thực hiện từ gốc repository (PowerShell):

```powershell
& tools/rideguard-simulator/.venv/Scripts/python.exe -m serial.tools.list_ports -v
subst R: (Get-Location).Path
& R:/firmware/.venv/Scripts/python.exe -m platformio run -d R:/firmware -e sensor_simulation
# Giữ BOOT khi bắt đầu; chỉ thả/reset theo thông báo của công cụ.
& firmware/.venv/Scripts/python.exe -u tools/rideguard-simulator/backup_and_switch.py --port COM5 --flash
```

Chỉ tạo R: nếu ký tự đó chưa được dùng. Công cụ dùng bản esptool 4.11.0 đã cài tại `.platformio/packages/tool-esptoolpy`; không cài dependency mới. `--flash` ghi bootloader 0x1000, partition 0x8000, boot_app0 0xe000, application 0x10000 sau khi backup đạt; không chạy erase_flash toàn chip hoặc ghi eFuse. Mỗi image có SHA-256 trong manifest.

**Khôi phục logger:** đóng app/Serial Monitor, kiểm SHA-256 của `full-flash.bin` khớp manifest/SHA256.txt; dùng đúng bo, vào bootloader bằng BOOT/EN, chạy lệnh đầy đủ trong **RESTORE.txt của backup đã đạt**. File toàn flash được ghi tại **0x0**, giữ flash mode/frequency/size (`keep`). Không ghi file full flash vào 0x10000. Yêu cầu write/hash verification thành công rồi thả BOOT và reset; đọc banner logger ở 460800. Quy trình khôi phục được ghi để sử dụng khi cần, không tự restore sau nghiệm thu.

## Bài nghiệm thu và tiêu chí

`accept_csv_flow.py` dùng chính Session/SerialLink của Sensor Lab, ở tốc độ **1× theo wall clock**, không giả lập RESULT:

1. Tổng hợp scenario 2: đi thẳng có mục tiêu, 6 giây; LEFT MONITOR, motion STRAIGHT.
2. Tổng hợp scenario 0: đổi hướng trái, 8 giây; có LEFT HIGH khi motion LEFT và heading dương.
3. Replay `left_approach_45s_dual.csv` + `imu_bmi160_45s.csv`, tới EOF khoảng 44,98 giây. Đây là **cặp dữ liệu giả lập ghép thử nghiệm**, rebase riêng/offset 0, không có bằng chứng thu đồng bộ. Gyro +8 cố định chỉ chứng minh luồng nhập/gửi/xử lý dữ liệu quay trái đều; không là bằng chứng chuyển làn hoàn chỉnh.
4. Scenario 5 hai mục tiêu, 3 lượt × 6 giây, đo lại trường hợp từng có khoảng trống. Không dùng `empty_frames_45s_dual.csv`.
5. `--ui-only`: mở cửa sổ Qt thật, chạy 8 giây, chờ START/STOP ACK, lưu ảnh và thời gian receive→paint callback. Không suy ra thời gian pixel vật lý từ callback.

Mỗi lượt lưu TX/RX JSONL thật, trace QPC, summary; đòi START và STOP ACK, không lỗi parser, không mất sequence RESULT, không tràn trace, ít nhất 8 RESULT/s và gap tối đa <200 ms trong phép thử. Đây là tiêu chí nghiệm thu thí nghiệm, không tăng timeout của app/bo. Percentile dùng nearest-rank. Clock PC `perf_counter_ns()` và ESP32 `micros()` tính độc lập, không trừ hai clock.

```powershell
Push-Location tools/rideguard-simulator
try {
  .venv/Scripts/python.exe -m pytest -q
  .venv/Scripts/python.exe -X utf8 accept_csv_flow.py --port COM5 --out ../../.local/csv-acceptance-2026-11-18
  .venv/Scripts/python.exe -X utf8 accept_csv_flow.py --port COM5 --ui-only --out ../../.local/csv-ui-2026-11-18
} finally { Pop-Location }
git diff --check
```

## Kết quả và giới hạn

Đã chạy Python suite: **105 passed, 0 failed** (0,55 giây); build firmware thành công. Nghiệm thu Serial/CSV/UI chờ backup và nạp đạt; chưa ghi kết quả dự đoán.

Không coi đổi đúng firmware là bằng chứng hết lỗi khoảng trống 1,3 giây. Chỉ kết luận trong cấu hình/thời lượng/số mẫu thực đo. Không kiểm chứng cảm biến thật, calibration/mount thật, BLE navigation có tải đồng thời, HUD/rung hoặc an toàn trên đường.
