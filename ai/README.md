# RideGuard AI — nghiên cứu trên PC

Cập nhật **19/11/2026**. Đã có pipeline causal dùng chung train/inference, model Random Forest huấn luyện trên **RideGuard_Synthetic_v1**, đánh giá theo split có sẵn và chế độ hai view trong Sensor Lab. AI **chưa chạy trên ESP32**, không thay bộ luật firmware, không có API inference backend.

- [Hướng dẫn dataset, feature, train/evaluate và hai màn hình](../docs/ai/sensor-lab.md).
- [Model card: nhãn, schema, số đo và giới hạn](../docs/ai/model-card-synthetic-v1.md).
- [Báo cáo PC / Qt / ESP32 thật](../docs/testing/ai-comparison-2026-11-19.md).

PowerShell từ gốc repo, sau khi chuẩn bị Python 3.11+ và dataset tại `data/RideGuard_Synthetic_v1`:

```powershell
# Tạo ai/.venv nếu chưa có; giữ môi trường riêng với simulator:
python -m venv ai/.venv
& ai/.venv/Scripts/python.exe -m pip install -r ai/requirements-training.txt
& ai/.venv/Scripts/python.exe -X utf8 data/RideGuard_Synthetic_v1/validate.py
& ai/.venv/Scripts/python.exe -X utf8 ai/sensor_lab.py train
```

Artifact hiện tại đã có tại `.local/ai/synthetic-v1`; lệnh train từ chối ghi đè. Đổi output bằng config mới khi tái lập, không xóa artifact đã dùng để báo cáo. Đường dẫn config tương đối từ repo, không hardcode ổ đĩa.

`sensor_lab.py` là entry point. Code shared ở `tools/rideguard-simulator/rideguard_sim/ml` để batch và app dùng đúng cùng extractor. `requirements-training.txt` pin dependency môi trường AI; package foundation trong `src/rideguard_ai` vẫn giữ API `session_split()` và test cũ. Hàm chia hash chỉ dành cho dữ liệu chưa có manifest, **không chia lại split dataset v1**. Có thể kiểm tra cả foundation và pipeline bằng:

```powershell
& ai/.venv/Scripts/python.exe -m pytest ai/tests -q
```

Dataset, feature cache, model joblib/pickle, prediction CSV và log trong `data/`/`.local/ai/` được ignore. Code/config/docs có thể theo dõi bằng Git; không commit artifact mặc định. Chỉ load model do pipeline tin cậy tạo; không nhận pickle tùy ý.

Model dùng cửa sổ 1 giây, bước 50 ms, radar + IMU quá khứ, giữ split 80/20/20 theo nhóm tham số. Test macro-F1 0,9013, recall HIGH 0,6804 chỉ mô tả dữ liệu tổng hợp; còn bỏ lỡ và cảnh báo sai. Chưa có dữ liệu thực đồng bộ/nhãn chuyên gia, hiệu chuẩn xác suất, đo an toàn thực địa hoặc triển khai model lên firmware. GPS/trip history không được đưa vào pipeline.
