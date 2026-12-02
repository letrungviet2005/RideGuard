# RideGuard_HUD_Simulator — Realtime Sensor Replay & ESP32 ST7789 HUD

**28/11/2026 — Warning V2:** desktop có bảng debug luật V2 PC riêng, không sửa CSV hoặc bố cục tracking. AI trong bảng này ghi `NOT TESTED`, không lấy `alarm` làm inference. Firmware tham chiếu trong thư mục này vẫn V1; đường HUD chính có V2 nằm tại `../firmware/src/rideguard_hud_nav.cpp`, chưa nạp lên bo. Xem [phạm vi](../RIDEGUARD_WARNING_V2.md), [test](../RIDEGUARD_WARNING_TEST_REPORT.md), [AI](../RIDEGUARD_AI_V1_VS_V2.md).

Dự án độc lập dùng để kiểm thử khả năng xử lý dữ liệu **Radar HLK-LD2417**, **IMU LSM6DS3**, mô hình **Random Forest v1 (48 cây, 32 đặc trưng)** và hiển thị phương tiện theo thời gian thực trên màn hình **ST7789 240×240** kết nối với **ESP32 thật** bằng cách phát lại file CSV theo đúng mốc thời gian gốc qua USB Serial.

Không yêu cầu radar hay IMU vật lý khi chạy chế độ CSV Replay và hoàn toàn độc lập với mã nguồn RideGuard chính.

---

## 1. Cấu trúc thư mục

```text
RideGuard_HUD_Simulator/
├── main.py                              # Điểm chạy nhanh: python main.py
├── run.bat                              # Chạy nhanh 1 click trên Windows
├── README.md                            # Hướng dẫn cài đặt, nạp firmware & sử dụng
├── TEST_REPORT.md                       # Báo cáo kết quả kiểm thử 20 test case
├── firmware/
│   ├── platformio.ini                   # Build PlatformIO (esp32_hud_sim)
│   └── RideGuard_HUD_Simulator/         # Thư mục sketch mở trực tiếp bằng Arduino IDE
│       ├── RideGuard_HUD_Simulator.ino  # Entry point ESP32 (Core 0 HUD 30 FPS + Core 1 Serial/AI)
│       ├── rideguard_ai_v1_model.h      # Mô hình Random Forest v1 đã đóng băng (48 cây, 32 đặc trưng)
│       ├── sensor_types.h               # Cấu trúc RadarTarget, SimRadarFrame, SimImuSample, HUD
│       ├── sensor_replay.h              # SensorReplayAdapter (CRC8-XOR, non-blocking Serial)
│       ├── ai_engine.h                  # Trích xuất 32 đặc trưng + 2-stage LPF + suy luận AI 20 Hz
│       └── hud_renderer.h               # Renderer ST7789 không nhấp nháy (dirty-rect, multi-target EMA)
├── desktop/
│   ├── main.py                          # Ứng dụng desktop Tkinter (HUD Preview + Debug Table + Log)
│   ├── csv_loader.py                    # Multi-format CSV Adapter (ESP32 Sync / Radar / IMU)
│   ├── replay_engine.py                 # Bộ phát lại dùng monotonic perf_counter() không trôi thời gian
│   ├── serial_manager.py                # Quản lý cổng COM pyserial an toàn luồng
│   ├── protocol.py                      # Giao thức framing $TYPE,SEQ,TS,PAYLOAD*CRC8
│   └── requirements.txt                 # pyserial, pytest
├── datasets/
│   ├── real_radar_recorded_excerpt.csv  # Trích đoạn dữ liệu radar thu thật từ LD2417
│   └── synthetic/                       # DỮ LIỆU MÔ PHỎNG TỔNG HỢP (đánh dấu rõ synthetic)
│       ├── generate_synthetic_datasets.py
│       ├── synthetic_center_approach.csv
│       ├── synthetic_sync_multi_lane_change.csv
│       └── synthetic_overtake_and_dropout.csv
├── tests/
│   └── test_hud_simulator.py            # Bộ 20 test case tự động (TC01–TC20)
└── logs/                                # Thư mục lưu log khi kiểm thử
```

---

## 2. Đấu dây ST7789 240×240 (giữ nguyên phần cứng gốc)

| Chân ST7789 | Chân ESP32 | Ghi chú |
| :--- | :---: | :--- |
| `SCL` / `SCLK` | **GPIO 18** | SPI Clock |
| `SDA` / `MOSI` | **GPIO 23** | SPI MOSI |
| `RES` / `RST` | **GPIO 2** | Reset |
| `DC` | **GPIO 15** | Data / Command |
| `CS` | **-1** (không dùng) | `SPI_MODE3`, `rotation=0`, `invertDisplay(true)` |
| `VCC` / `GND` | **3V3 / GND** | Màn hình 240 × 240 pixels |

---

## 3. Hướng dẫn nạp firmware ESP32

### Cách A — Dùng Arduino IDE

1. **Không cần cài thêm thư viện màn hình ngoài** — firmware dùng trực tiếp `SPI.h` (`st7789_direct.h`, `10 MHz`, `SPI_MODE3`, `MSBFIRST`, `RGB565`, `MADCTL=0x00`) đã kiểm chứng trên phần cứng thật.
2. Mở file `firmware/RideGuard_HUD_Simulator/RideGuard_HUD_Simulator.ino`.
3. Chọn Board: **ESP32 Dev Module** (hoặc **NodeMCU-32S**), chọn đúng cổng **COM**, bấm **Upload**.

### Cách B — Dùng PlatformIO (PowerShell tại thư mục gốc RideGuard)

```powershell
subst R: "$PWD"
& R:\firmware\.venv\Scripts\python.exe -m platformio run -d R:\RideGuard_HUD_Simulator\firmware -e esp32_hud_sim -t upload --upload-port COM5
subst R: /D
```

*(Thay `COM5` bằng cổng COM thực tế của ESP32.)*

---

## 4. Cài đặt và khởi chạy ứng dụng Desktop

### Cài đặt thư viện Python

```powershell
cd RideGuard_HUD_Simulator
pip install -r desktop\requirements.txt
```

### Khởi chạy bằng một lệnh

```powershell
python main.py
```

Hoặc nhấp đúp file **`run.bat`** trên Windows.

---

## 5. Hướng dẫn kết nối COM và phát lại CSV

1. Cắm cáp USB nối ESP32 (đã nạp `RideGuard_HUD_Simulator.ino` và gắn ST7789) vào máy tính.
2. Ở mục **1. Dataset CSV**, bấm **Chọn file CSV...** và chọn một file CSV bất kỳ (hỗ trợ tự động nhận diện: file đồng bộ ESP32 30–31 cột `dongbo_*.csv`, file Radar LD2417 đơn/kép, file IMU LSM6DS3/BMI160). Nếu CSV thiếu cột timestamp, phần mềm sẽ yêu cầu nhập tần số lấy mẫu giả định (Hz) và gắn nhãn cảnh báo rõ ràng.
3. Ở mục **2. Kết nối ESP32**, bấm **Làm mới**, chọn đúng cổng **COM**, giữ tốc độ **460800** baud và bấm **Connect ESP32**. Khi ESP32 phản hồi `$HUD`, khung **HUD Preview** sẽ tự chuyển sang nhãn xanh **`TRẠNG THÁI THỰC TẾ TỪ ESP32`**.
   - Nếu chưa cắm ESP32, bạn vẫn có thể phát lại offline: khung Preview sẽ hiển thị nhãn vàng **`GIÁ TRỊ DỰ KIẾN (PC Preview — chưa kết nối ESP32)`**.
4. Chọn **AI Mode** (chạy Random Forest 48 cây trên ESP32) hoặc **Raw Tracking Mode**, chọn **Vị trí gắn** radar (`Giữa xe`, `Gương Trái -0.25m`, `Gương Phải +0.25m`).
5. Bấm **Start Replay** để phát dữ liệu đúng theo mốc thời gian gốc. Có thể dùng **Pause / Resume / Stop / Restart** và đổi tốc độ **0.5x / 1x / 2x** trực tiếp.

---

## 6. Giao thức USB Serial (CRC8-XOR Framing)

Mỗi bản tin là một dòng ASCII kết thúc bằng `\n`: `$<BODY>*<CRC8_HEX>\n`.

- **PC → ESP32:**
  - `$RADAR,<seq>,<ts_us>,<n>,<id1>,<dir1>,<y1_m>,<v1_kmh>,<ang1>,<assoc1>,<dur1>,...*<HH>` *(gộp nhiều phương tiện cùng timestamp vào 1 frame)*
  - `$IMU,<seq>,<ts_us>,<ax_g>,<ay_g>,<az_g>,<gx_dps>,<gy_dps>,<gz_dps>,<temp_c>*<HH>`
  - `$CTRL,<seq>,<ts_us>,<PING|RESET|STOP|PAUSE|RESUME|MODE|MOUNT>[,arg1[,arg2]]*<HH>`
- **ESP32 → PC:**
  - `$ACK,<seq>,<ts_us>,<status>*<HH>` / `$ERR,<seq>,<ts_us>,<CRC|FMT|OVERFLOW>*<HH>`
  - `$HUD,<seq>,<ts_us>,<ai_en>,<ai_lvl>,<pN>,<pM>,<pH>,<infer_us>,<render_us>,<n>,<id>,<hudX>,<hudY>,<fwd>,<lat>,<v>,<ang>,...*<HH>`

---

## 7. Chạy bộ kiểm thử tự động

```powershell
cd RideGuard_HUD_Simulator
python -m unittest discover -s tests -v
```
