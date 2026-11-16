# Demo chỉ đường Android → BLE → ESP32

Ngày 17/11/2026. Dùng app hiện có `apps/mobile`; không cần backend, tài khoản hoặc bind
serial. Điểm dừng: ESP32 decode, giữ RAM, ghi Serial, trả ACK. Chưa HUD/TFT/radar/IMU/rung.
Nguồn thử và Maps tương lai cùng đi qua `NavigationInstruction` →
`NavigationBleClient.submit()` → RX → ESP32 → TX ACK. Không có SDK/key/sự kiện Maps
trong source hiện tại; không mở Maps Intent rồi coi là turn-by-turn.

## Nạp firmware demo

Repo dùng `nodemcu-32s`, Arduino ESP32 2.0.17, PlatformIO espressif32 6.12.0.
Environment mới `ble_navigation_demo` chỉ build file demo; source và hai environment
radar cũ được giữ. Không có logger LD2417 hoàn chỉnh trong source đã đọc. COM5 được
Windows nhận là CP210x; log chương trình trước demo là `LED ON/OFF - hardware check`.
Nạp demo thay chương trình đang chạy. Không erase toàn bộ flash.

PowerShell từ gốc repo (R: phải trống; nếu đã map thì kiểm tra đúng workspace):

```powershell
subst R: "$PWD"
& R:\firmware\.venv\Scripts\python.exe -m platformio run -d R:\firmware -e ble_navigation_demo
& R:\firmware\.venv\Scripts\python.exe -m platformio device list
& R:\firmware\.venv\Scripts\python.exe -m platformio run -d R:\firmware -e ble_navigation_demo -t upload --upload-port COM5
& R:\firmware\.venv\Scripts\python.exe -m platformio device monitor -p COM5 -b 115200
```

Chỉ dùng COM5 sau khi xác nhận đúng bo của lượt hiện tại. Nếu boot 0x13, giữ BOOT,
bấm/thả EN rồi kết nối esptool trong download mode; có bo cần giữ BOOT đến khi thấy
`Chip is ESP32`. Đóng Serial Monitor trước upload. Không chọn COM3/COM4 Bluetooth SPP.
Khi xong monitor dùng Ctrl+C; chỉ gỡ mapping mình tạo bằng `subst R: /D`.

Log mong đợi (mẫu, không phải bằng chứng đã quan sát):

```text
[NAV SELFTEST] PASS 14 parser vectors
[BLE] advertising name=RideGuard-XXXX service=b7631000-4c6f-4a90-9f78-36ebfc170001
[NAV RX] seq=1 maneuver=LEFT distance_m=50
[NAV TX] A,1
```

Nạp lại foundation LD2417 bằng cùng lệnh upload với `-e ld2417`, hoặc LD2451 với
`-e ld2451`. Hai bản này là foundation, **không phải firmware nháy LED/logger bên
ngoài đang có trên bo**. Muốn trở lại chương trình ngoài repo cần binary/flash backup
hoặc source gốc của nó; không coi foundation là khôi phục chương trình cũ.

## Build/cài Android và thao tác điện thoại

Gradle wrapper hiện đã về 8.11.1 với checksum tương ứng; giữ kiểm tra checksum.

```powershell
$env:JAVA_HOME=(Resolve-Path '.local/jdk21/jdk-21.0.13+9').Path
$env:ANDROID_HOME="$env:LOCALAPPDATA/Android/Sdk"
.\apps\mobile\gradlew.bat -p apps/mobile :app:assembleDebug :app:testDebugUnitTest :app:lintDebug
& "$env:ANDROID_HOME/platform-tools/adb.exe" devices
& "$env:ANDROID_HOME/platform-tools/adb.exe" install -r apps/mobile/app/build/outputs/apk/debug/app-debug.apk
```

APK: `apps/mobile/app/build/outputs/apk/debug/app-debug.apk`, package
`com.rideguard.mobile.debug`. URL REST mặc định emulator không ảnh hưởng BLE;
nếu cần REST trên điện thoại dùng tham số API LAN theo [setup](local-setup.md).

1. Mở RideGuard → **Kết nối Bluetooth** ở login (kể cả BE lỗi) hoặc tab Thiết bị/chi tiết gương.
2. Cấp quyền Nearby devices trên Android 12+. Android 8–11 cần quyền vị trí và bật dịch
   vụ vị trí để quét BLE; app không lấy GPS cho demo, không xin background location.
3. Bật Bluetooth, bấm **Quét gương**. Chọn tên/MAC của bo đúng với log Serial; không auto-connect.
4. Chờ **Sẵn sàng · RX Write + TX Notify**, bấm **Rẽ trái · 50 m**. So sequence trong
   `Gói gửi`, dòng `ESP32 đã nhận · ACK A,n` và `[NAV RX]/[NAV TX]` trên Serial.
5. Bấm phải 120 m, rồi Kết thúc sau khi lệnh trước có kết quả. Nút bị khóa khi đang gửi.
6. Ngắt, quét/chọn lại và gửi mới; firmware phải quảng bá lại không cần reset bo.
7. Rút nguồn ESP32 hoặc dùng peripheral không trả ACK: app phải báo chưa xác nhận,
   không được suy ra ACK từ callback write. Rời màn/nền cũng ngắt, không giữ lệnh cũ.

Không có thiết bị trong adb: bật Developer options/USB debugging, dùng cáp dữ liệu,
chấp nhận RSA trên điện thoại, kiểm tra driver. Emulator không thay thế kiểm chứng
BLE radio với ESP32. Chưa nhận ACK: kiểm TX CCCD, đúng UUID/firmware, khoảng cách và
log lỗi; timeout 5 giây đóng kết nối, quét/chọn lại. Không tắt CORS/CSRF để chữa BLE.

## Điểm tích hợp Maps

`navigation/NavigationProtocol.kt` định nghĩa `NavigationInstruction(maneuver, distanceMeters)`.
Các nút thử dùng chính `NavigationBleClient.submit()`. Adapter SDK tương lai chuyển
sự kiện maneuver/distance vào kiểu này; bỏ chỉ dẫn cũ khi bận, chỉ giữ giá trị mới nhất,
gửi khi đổi thao tác hoặc vượt ngưỡng thay đổi khoảng cách đã chốt. Hiện sender từ chối
lệnh khi chưa Ready/đang bận, không tự queue. Khi mở rộng phải bổ sung nguồn dữ liệu,
foreground lifecycle, TTL và kiểm thử thực; demo hiện chỉ chạy màn foreground.
Không dùng Accessibility/đọc thông báo, không lưu tọa độ/trips.

## Kiểm chứng và giới hạn

- Firmware demo build đạt: RAM 39.052 byte, flash 1.131.893 byte (86,4% app partition).
- Android assembleDebug, assembleDebugAndroidTest, lintDebug và 26 JVM test đạt (17 test REST cũ + 9 test navigation).
  Lint: 0 errors, 9 warnings (8 dependency, 1 usesPermissionFlags chỉ áp dụng API31+). Bốn instrumentation test đã compile, chưa chạy. Test mới bao phủ encode/limits, ACK đúng/sai/đến trước write callback, rapid press,
  timeout/ACK muộn, disconnect/write fail, firmware error và sequence không wrap.
- Có 14 parser vectors C++ chạy self-test lúc boot; đã quan sát PASS trên COM5 sau nạp (xem log thật bên dưới).
- Không sửa BE/database, không gọi endpoint ACK cấu hình, không phát telemetry giả.
- Lượt lint đầu lỗi nội bộ KaModule khi thêm file trong lúc build; chạy lại ổn định đạt,
  không disable lint/assertion.

Định dạng/giới hạn/UUID chính thức cho demo ở [BLE contract](../../contracts/ble-protocol.md).
Quyền và API GATT đối chiếu [Android Bluetooth permissions](https://developer.android.com/develop/connectivity/bluetooth/bt-permissions)
và [BluetoothGatt](https://developer.android.com/reference/android/bluetooth/BluetoothGatt).

## Kết quả phần cứng thực tế — 17/11/2026

- Bo duy nhất USB: CP210x COM5, ESP32-D0WD-V3 rev3.1, flash4MB, MAC chip d4:e9:f4:e8:d4:54.
- Đã đọc đủ 4.194.304 byte flash trước khi nạp, giữ tại `.local/esp32-com5-before-navigation-2026-11-17.bin` (gitignored).
  SHA256 `FF0194B26C6B2A04F92BA4F6E66DEE024E59B0D28E67A603E26D91899AC79E60`.
- Đã chạy upload environment `ble_navigation_demo` vào COM5: SUCCESS, `Hash of data verified`.
  Không erase toàn flash; uploader ghi bootloader/partition/boot_app0/app cần thiết.
- Bo cần giữ BOOT trong lúc esptool kết nối; các lượt đầu boot0x13/no serial không ghi flash.
  Sao lưu đầu bị ngắt khi chưa xong; bản final đã đọc đủ4MB trước upload. Sau upload
  thả BOOT và reset EN; đã đọc log boot/application qua Serial115200.
- Log thật (không phải log gửi/ACK):

```text
[NAV SELFTEST] PASS 14 parser vectors
[BLE] advertising name=RideGuard-E9D4 service=b7631000-4c6f-4a90-9f78-36ebfc170001
[NAV] demo only; no HUD/radar/IMU/rung; TTL=10000ms; no pairing security
```

Đây là bằng chứng chương trình khởi động và gọi quảng bá, chưa xác nhận điện thoại
scan thấy service qua radio. `adb devices` không có thiết bị; không cài APK lên điện thoại,
không có cặp log Android TX ↔ ESP32 ACK thật. Các mục nghiệm thu tìm gương/Ready,
trái50/phải120/END, reconnect không reset và no-ACK trên radio **chưa chạy**. Test JVM
đã kiểm logic no-ACK/timeout nhưng không thay thế thử radio. BLE config, Maps thật,
HUD và cảm biến chưa triển khai.

APK đã build: `apps/mobile/app/build/outputs/apk/debug/app-debug.apk` (22.371.964 byte),
SHA256 `C335139EBF7A7B96CAC7A68AC8D7EA5D338D531658612681DDA30E009F74666B`.
Logs lượt này ở `.local/ble-android-final.log`, `.local/ble-upload-final.log`,
`.local/ble-serial-boot.log`, `.local/ble-foundation-build.log` (không commit).
Ba environment firmware đều build đạt; contract checker và diff whitespace được kiểm tra.

### Khôi phục chương trình trước demo

Chỉ khi muốn thay demo bằng bản cũ trên **chính bo này**: giữ BOOT theo quy trình trên,
đóng monitor, kiểm tra file backup/hash, rồi chạy từ gốc repo:

```powershell
Get-FileHash .local/esp32-com5-before-navigation-2026-11-17.bin -Algorithm SHA256
& "$env:USERPROFILE/.platformio/penv/Scripts/python.exe" "$env:USERPROFILE/.platformio/packages/tool-esptoolpy/esptool.py" --chip esp32 --port COM5 --baud 460800 write_flash 0x0 .local/esp32-com5-before-navigation-2026-11-17.bin
```

Đây là hướng dẫn, **chưa chạy restore**. Sau verify thả BOOT và bấm EN. Bản backup
chứa toàn bộ flash/NVS của bo, không commit/chia sẻ công khai. Source/logger cũ bên
ngoài repository cần giữ riêng; bản foundation trong repo không thay thế source đó.
