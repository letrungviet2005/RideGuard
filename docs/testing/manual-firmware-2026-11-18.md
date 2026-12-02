# Bộ firmware nạp tay — 18/11/2026

## Trạng thái bàn giao

Đã dừng thử backup và chuyển firmware tự động theo yêu cầu. Không có tiến trình đọc/backup/PlatformIO upload đang chạy. Đã mở COM5 độc quyền rồi đóng ngay để xác nhận cổng rảnh; không đọc/ghi dữ liệu Serial. **Không nạp, không erase, không thử backup thêm trong lượt đóng gói này.** Các backup/partial cũ giữ nguyên; backup toàn flash của logger hiện tại **chưa đạt**.

Đã build **sensor_simulation SUCCESS** và **sensor_logger SUCCESS**, merge offline và kiểm tra payload. Đây là bằng chứng build/đóng gói, **chưa chạy binary vừa bàn giao trên bo**; chưa nghiệm thu ACK, warning CSV hoặc lỗi khoảng trống RESULT 1,3 giây.

Kiểm tra bàn giao: SHA-256 của 26 file trong bộ khớp `SHA256SUMS.txt`, các segment trong merged khớp BIN nguồn, ZIP kiểm CRC đạt; `git diff --check` không lỗi whitespace (có cảnh báo CRLF của file có sẵn). Hash các source bộ luật/input/navigation được bảo vệ không đổi. Không chạy lại test runtime hoặc suite Python trong lượt chỉ đóng gói này.

## File để nạp

Từ gốc repository:

- Bộ đầy đủ: `.local/firmware-manual-2026-11-18/`.
- Simulator: `.local/firmware-manual-2026-11-18/sensor_simulation/sensor_simulation-merged-0x0.bin` — **nạp tại 0x0**, 1226736 byte.
- Logger build từ source: `.local/firmware-manual-2026-11-18/sensor_logger/sensor_logger-merged-0x0.bin` — **nạp tại 0x0**, 357856 byte.
- Mỗi thư mục có `bootloader.bin`, `partitions.bin`, `boot_app0.bin`, `firmware.bin`, `flash-files.args`, partition CSV đã chọn, partition binary đã giải mã, `image-info.txt` và log merge.
- `manifest.json`: SHA-256/offset/dung lượng của từng BIN, source hash, Git HEAD kèm trạng thái dirty, metadata build. `SHA256SUMS.txt` bao phủ file trong bộ bàn giao. `platformio-envdump.txt` và `build.log` lưu bằng chứng chọn offset/dependency.
- Bản ZIP cùng tên nằm cạnh thư mục; SHA-256 ZIP trong file `.zip.sha256`.

Phiên bản bộ đóng gói: **manual-20261118-181916+0700**. Workspace còn thay đổi chưa commit; không coi Git HEAD riêng lẻ đại diện đầy đủ source. App descriptor hiện dùng metadata của Arduino/ESP-IDF (có compile time thư viện năm 2024); **không dùng trường đó làm ngày build RideGuard**. Định danh chính xác binary bằng SHA-256 và manifest.

SHA-256 merged simulator:

```text
36957770c66206ef142aa920288b3a51ee64d6955ae934a504749ab22202a0c0
```

SHA-256 merged logger:

```text
dbafe28128407b9be87ebe5208d8ae456a44272e1d58562c165953056e62be19
```

## Bo, toolchain và offset thực tế

Target PlatformIO **nodemcu-32s**, chip **ESP32 cổ điển**, flash **4 MB**, DIO, 40 MHz; không chọn ESP32-S3/C3. Bo đã nhận diện trước đó: ESP32-D0WD-V3 revision 3.1, CP210x, COM5. Hãy quét lại cổng nếu vừa cắm lại. Build dùng PlatformIO Core 6.1.18, espressif32 6.12.0, Arduino package `3.20017.241212+sha.dcc1105b` (core 2.0.17), ESP-IDF 4.4.7, GCC `8.4.0+2021r2-patch5`, **esptool 4.9.0**. Simulator dùng ArduinoJson 6.21.5. Có cảnh báo máy có nhiều PlatformIO Core; hai environment vẫn build đạt bằng executable được ghi dưới đây, không sửa cài đặt toàn máy.

Offset lấy từ **FLASH_EXTRA_IMAGES và ESP32_APP_OFFSET trong envdump** của từng environment, không lấy từ quy ước đoán:

- `0x1000` → `bootloader.bin` (17536 byte).
- `0x8000` → `partitions.bin` (3072 byte).
- `0xe000` → `boot_app0.bin` (8192 byte), đúng dependency path do build chọn.
- `0x10000` → `firmware.bin`: simulator 1161200 byte; logger 292320 byte.

**Merged BIN chỉ nạp tại 0x0; BIN ứng dụng rời chỉ nạp tại 0x10000.** Không trộn partition/BIN giữa hai thư mục. Đã kiểm tra header bootloader/application (checksum và validation hash), partition MD5, ứng dụng vừa partition và merged chứa đúng từng input.

## Partition và ảnh hưởng dữ liệu

So sánh binary partition đã build:

- Cả hai: NVS `[0x9000,0xe000)`, otadata `[0xe000,0x10000)`, coredump `[0x3f0000,0x400000)`.
- Logger `default`: app0 `[0x10000,0x150000)`, app1 `[0x150000,0x290000)`, SPIFFS `[0x290000,0x3f0000)`.
- Simulator `huge_app`: app0 `[0x10000,0x310000)`, **không có app1**, SPIFFS `[0x310000,0x3f0000)`.

Không đọc thêm flash trong lượt này. Đọc offline vùng 0x8000 từ partial 1421312 byte cũ cho partition MD5 hợp lệ, layout khớp logger `default`. Nguồn bằng chứng và SHA-256 vùng bảng nằm trong `previous-layout-observation.json`. Toàn flash của bo vẫn chưa được backup/kiểm chứng, và không xác nhận firmware cũ trùng byte với logger build mới.

**Nạp simulator thay logger đang chạy.** Chuyển partition làm thay đổi cách truy cập dữ liệu: app simulator có không gian mở rộng chồng vùng app1/SPIFFS cũ; SPIFFS mới bắt đầu ở địa chỉ khác. Nạp lại logger build mới khôi phục chương trình/layout từ source, **không khôi phục dữ liệu đã bị ghi đè hoặc binary logger cũ**.

Merged raw BIN đệm khoảng trống bằng `0xff`, gồm NVS: nạp simulator merged sẽ ghi/xóa các sector trong `[0x0,0x12c000)`; logger merged `[0x0,0x58000)`. Không có padding tới toàn 4 MB. Vì vậy merged tiện nạp một file nhưng **sẽ mất NVS trong vùng đệm**, dù không chọn erase-all. Nếu cần tránh ghi NVS, dùng **BIN rời** theo mục dưới; vẫn ghi otadata/partition/application và vẫn có rủi ro do layout đổi. Không mặc định erase toàn flash. Đây là hành vi của [Espressif esptool — merge_bin/write_flash](https://docs.espressif.com/projects/esptool/en/release-v4/esp32/esptool/basic-commands.html#merge-binaries-for-flashing-merge-bin).

## Nạp tay bằng Espressif esptool 4.9.0

Các lệnh sau là **hướng dẫn cho bạn thực thi**, chưa được chạy lên bo trong lượt này. Dùng esptool CLI đã có từ dependency build; không cần thêm script tự upload. Không chạy `backup_and_switch.py` hoặc `platformio -t upload` khi chỉ muốn đóng gói.

1. Đóng Sensor Lab, Serial Monitor, công cụ capture và các cửa sổ đang giữ COM. Nếu có thiết bị ngoài nối chung GPIO1/TX0 và GPIO3/RX0, tránh để chúng truyền trên UART0 khi nạp. Quét cổng bằng lệnh đầu tiên dưới đây.
2. Mở PowerShell tại gốc repository. Chuẩn bị biến; chọn **một** environment. Mặc định ví dụ là simulator.

```powershell
& tools/rideguard-simulator/.venv/Scripts/python.exe -m serial.tools.list_ports -v
$repoRoot = (Get-Location).Path
$bundle = Join-Path $repoRoot '.local/firmware-manual-2026-11-18'
$metadata = Get-Content (Join-Path $bundle 'manifest.json') -Raw | ConvertFrom-Json
$selected = 'sensor_simulation' # Đổi thành 'sensor_logger' khi muốn nạp logger build mới.
$imageMetadata = $metadata.environments.$selected
$imageDir = Join-Path $bundle $selected
$image = Join-Path $imageDir $imageMetadata.merged.file
$python = Join-Path $repoRoot 'firmware/.venv/Scripts/python.exe'
$esptool = $imageMetadata.uploader_build_source
$serialPort = 'COM5' # Thay bằng cổng vừa quét nếu khác.
if ((Get-FileHash -LiteralPath $image -Algorithm SHA256).Hash.ToLowerInvariant() -ne $imageMetadata.merged.sha256) {
    throw 'SHA-256 merged BIN không khớp manifest; dừng nạp.'
}
```

`uploader_build_source` là đường dẫn dependency chính xác trên máy build. Nếu mang ZIP sang máy khác, cài esptool phiên bản 4.x phù hợp rồi thay `$python`/`$esptool`; đường dẫn tuyệt đối trên máy cũ sẽ không tồn tại. Cú pháp ở đây là **4.9.0**, không sao chép nguyên sang CLI 5.x mà không kiểm tra help.

3. **Vào download mode:** giữ BOOT, nhấn rồi thả EN/RESET, sau đó chạy lệnh. Dùng `--before no_reset` để không thực hiện chuỗi auto-reset đã từng gây khó kết nối trên bo này. Khi thấy kết nối thành công/`Uploading stub` hoặc `Writing`, thả BOOT; không bấm EN/rút cáp lúc ghi. Nếu chưa kịp thả, sau ghi xong hãy thả BOOT và nhấn EN một lần để chạy.
4. Chọn **một trong hai cách ghi**, sau khi đã hiểu phần ảnh hưởng dữ liệu.

**Cách A — một merged BIN (ghi cả khoảng trống NVS):**

```powershell
& $python $esptool --chip esp32 --port $serialPort --baud 115200 --before no_reset --after hard_reset write_flash --flash_mode keep --flash_freq keep --flash_size keep 0x0 $image
if ($LASTEXITCODE -ne 0) { throw 'Nạp chưa thành công; không nghiệm thu runtime.' }
```

**Cách B — các BIN rời (không ghi khoảng trống NVS):** Kiểm hash từng BIN trước, rồi chạy đúng bốn offset đã lấy từ build.

```powershell
foreach ($entry in $imageMetadata.files) {
    $part = Join-Path $imageDir $entry.file
    if ((Get-FileHash -LiteralPath $part -Algorithm SHA256).Hash.ToLowerInvariant() -ne $entry.sha256) {
        throw "SHA-256 không khớp: $($entry.file)"
    }
}
Push-Location $imageDir
try {
    & $python $esptool --chip esp32 --port $serialPort --baud 115200 --before no_reset --after hard_reset write_flash --flash_mode keep --flash_freq keep --flash_size keep 0x1000 bootloader.bin 0x8000 partitions.bin 0xe000 boot_app0.bin 0x10000 firmware.bin
    if ($LASTEXITCODE -ne 0) { throw 'Nạp chưa thành công.' }
} finally { Pop-Location }
```

Baud **115200** ở lệnh nạp chỉ là tốc độ bootloader; không phải baud Sensor Lab. Không thêm `erase_flash`, `--erase-all`, `--force`, không sửa eFuse.

5. **Xác minh ghi:** yêu cầu exit code 0 và thông báo `Hash of data verified` cho các vùng. Nếu muốn verify độc lập, vào BOOT/EN lại rồi chạy lệnh tương ứng; không dùng merged verify sau khi nạp BIN rời vì khoảng trống không được ghi giống merged.

```powershell
# Sau Cách A:
& $python $esptool --chip esp32 --port $serialPort --baud 115200 --before no_reset --after hard_reset verify_flash 0x0 $image

# Hoặc sau Cách B (đứng tại đúng thư mục environment):
Push-Location $imageDir
try {
    & $python $esptool --chip esp32 --port $serialPort --baud 115200 --before no_reset --after hard_reset verify_flash 0x1000 bootloader.bin 0x8000 partitions.bin 0xe000 boot_app0.bin 0x10000 firmware.bin
} finally { Pop-Location }
```

Chỉ coi verify đạt nếu exit code 0 và digest matched/verify OK. Nếu lỗi kết nối: kiểm cổng, đóng monitor, vào BOOT/EN lại. Nếu báo sai chip/secure boot/encryption thì dừng, không dùng force. Khi xong, thả BOOT hoàn toàn, nhấn EN/RESET; đóng esptool trước khi mở app.

## Sau nạp simulator: ACK trước khi chạy kịch bản

Runtime **sensor_simulation = 921600 baud, 8N1**. Mở từ gốc repo:

```powershell
.\scripts\run-simulator.ps1
```

Quét lại COM → chọn CP210x đúng bo → đặt 921600 → Kết nối → chờ trạng thái Serial sẵn sàng → Bắt đầu/Reset phiên. Trong log cần thấy **TX SESSION_START** và **RX ACK với command SESSION_START, cùng session_id/seq**, sau đó state RUNNING và RESULT. Mở COM thành công không đồng nghĩa đã có ACK. Nếu ACK timeout, chưa chạy warning acceptance; kiểm firmware đã chọn, baud, reset và monitor khác.

Sau ACK mới thử: đi thẳng có mục tiêu (MONITOR); đổi hướng trái với mục tiêu gần (HIGH trái); nhập radar `left_approach_45s_dual.csv` và IMU `imu_bmi160_45s.csv`. Cặp CSV này là **giả lập ghép thử nghiệm**, không có bằng chứng thu đồng bộ. Gyro +8 cố định chỉ kiểm luồng nhập/gửi/xử lý quay trái đều, không xác nhận chuyển làn đầy đủ. Không dùng file `empty_frames_45s_dual.csv` làm bằng chứng khung rỗng.

Có thể chạy harness sau khi đóng UI/monitor để lưu TX/RX và đo lại RESULT:

```powershell
Push-Location tools/rideguard-simulator
try {
    .venv/Scripts/python.exe -X utf8 accept_csv_flow.py --port COM5 --out ../../.local/manual-acceptance
} finally { Pop-Location }
```

Harness này chỉ giao tiếp ứng dụng, không nạp/backup. Kết quả runtime phải được ghi sau khi chạy thực tế; bộ bàn giao chưa có kết quả đó.

## Nạp lại logger từ source

Thực hiện lại các bước trên với `$selected = 'sensor_logger'`, dùng đúng merged hoặc bốn BIN rời trong thư mục logger. **Đây là bản build từ source hiện tại, chưa xác nhận giống từng byte với logger đang nằm trên bo.** Runtime logger build này là **921600 baud**, khác logger cũ đã quan sát banner ở **460800**. Nó xuất log thu cảm biến, không ACK SESSION_START hay RESULT của simulator. Wiring và thu dữ liệu xem [THU-LOG-THAT.md](../../tools/rideguard-simulator/THU-LOG-THAT.md); cảm biến thật còn cần kiểm chứng riêng.

## Build/đóng gói lại

Các lệnh offline đã dùng, chạy từ gốc repo. R: được tạo tạm vì đường dẫn workspace có khoảng trắng; chỉ tạo khi ký tự đó chưa được dùng, và bỏ mapping sau khi build xong nếu chính bạn vừa tạo nó.

```powershell
subst R: (Get-Location).Path
& R:/firmware/.venv/Scripts/python.exe -m platformio run -d R:/firmware -e sensor_simulation -e sensor_logger
& R:/firmware/.venv/Scripts/python.exe -m platformio run -d R:/firmware -e sensor_simulation -e sensor_logger -t envdump
```

Lượt bàn giao lưu stdout/stderr vào `.local/manual-firmware-build-2026-11-18.log` và `.local/manual-envdump-2026-11-18.log`, rồi chạy:

```powershell
& firmware/.venv/Scripts/python.exe scripts/package-manual-firmware.py --envdump .local/manual-envdump-2026-11-18.log --build-log .local/manual-firmware-build-2026-11-18.log --out .local/firmware-manual-2026-11-18
```

Script yêu cầu thư mục output mới (đổi tên khi đóng gói lại), không truy cập Serial; trích offset/dependency từ envdump, kiểm partition và payload merged. Lưu/hash/ZIP bổ sung là artifact của lần bàn giao này. Không sửa source logger hoặc environment trong lượt này.
