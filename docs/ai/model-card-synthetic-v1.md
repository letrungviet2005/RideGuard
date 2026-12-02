# Model card — RideGuard Synthetic v1 / rg-causal-v1

Ngày: **19/11/2026**. Model nghiên cứu PC, 100% dữ liệu tổng hợp. Không phải bộ phân loại va chạm đã kiểm định, không dùng để tuyên bố an toàn giao thông hoặc thay bộ luật cảnh báo thật.

## Dữ liệu, nhãn và split

120 phiên × 24 giây danh nghĩa; mỗi phiên 4.800 IMU 200 Hz, 740 dòng frame radar (cả OK/0 và DROPPED), labels 20 Hz từng bên tới 21,45 giây. Không gán NONE cho đuôi thiếu nhãn tương lai. Giữ sessions.json: nhóm 0–7 train (80), 8–9 validation (20), 10–11 test (20). Họ kịch bản vẫn xuất hiện trong cả ba split; đây không phải kiểm tra generalization sang họ tình huống mới.

NONE/MONITOR/HIGH theo oracle: vùng dọc thân xe −40..+2 m, ngang tối đa 7 m; HIGH khi mục tiêu trong vùng có chồng vùng bao với ego trong 2,5 giây tới (|ΔX|≤2 m, |ΔY|≤0,8 m). Đây là proxy hình học, không phải nhãn chuyên gia. UNKNOWN là lớp chất lượng bên ngoài ba nhãn ML.

Fingerprint dataset SHA-256: `c1ff846553856af95c8f6dbc8e45d139ac454cc64dedddeceb568509f6709f20`. Danh sách hash từng file và split cụ thể lưu tại `.local/ai/synthetic-v1/fingerprint.json` và `split.json`. Validator PASS trước train; không chạy generate.py hoặc sửa CSV gốc.

## Feature và thời gian

Schema **rg-causal-v1**, 32 feature có thứ tự cụ thể trong `schema.json` và hằng `FEATURES`. Tại mỗi 50 ms, cửa sổ đóng `[t−1s,t]` chỉ dùng mẫu có timestamp ≤t. 200 Hz có thể có 201 mẫu ở cửa sổ đủ hai biên. 1 giây đầu warm-up UNKNOWN. IMU quá 50 ms hoặc một trong hai radar quá 260 ms thì UNKNOWN; không forward-fill vô hạn. Thêm guard tuổi kết quả trên PC ở UI, độc lập với sensor time.

- Số radar-track trong vùng từng bên; nearest y (m), angle (độ), lateral trái (m); chọn đại diện bằng khoảng cách hiện tại, không dùng conflict_target_id.
- Closing có dấu (m/s) = giảm y của cùng track / thời gian, dùng hai đầu chuỗi quá khứ; không lấy v_kmh không dấu làm closing. Track key gồm session/radar/track ID; không nối hai radar bằng ID, không dùng ID số học làm feature, không nối qua lúc track biến mất. Cùng xe được hai radar thấy có thể đếm hai track, chưa có fusion nhận dạng xe.
- Số mẫu/độ dài chuỗi track, associated, radar age (ms), tỷ lệ thiếu frame ước lượng từ số frame thực nhận so với chu kỳ 65 ms; OK/0 là quan sát hợp lệ, DROPPED không phải frame rỗng.
- Tuổi IMU (ms), số mẫu và cờ missing. Với sáu kênh ax/ay/az m/s², gx/gy/gz độ/s: last/mean/std dân số. Gia tốc đổi từ g bằng 9.80665; RAW/temp không là feature.

Không centered rolling, nearest join tương lai, đạo hàm trung tâm hoặc nội suy qua tương lai. Không có label, oracle overlap, seed, tên kịch bản, split hay session ID trong vector. Metadata chỉ dùng chọn split và báo cáo; oracle file chỉ vẽ, không dùng inference. Chưa chuẩn hóa/impute bằng fit: số 0 chỉ là sentinel feature khi thiếu kèm cờ; guard UNKNOWN chặn dự đoán khi stale.

Phân bên theo hệ thân xe X tiến/Y trái/Z lên và mount dataset ±0,25 m. ESP32 hiện dùng ±0,4 m; khác biệt này được công bố, không âm thầm đổi luật để khớp AI.

## Huấn luyện và chọn model

Seed **20261119**. Fit trên 65.600 hàng READY từ 68.800 hàng train. Không fit trên validation/test. Bảy ứng viên cố định:

- DummyClassifier prior: macro-F1 validation 0,2868; recall HIGH 0.
- Decision Tree sâu 4/8, min_samples_leaf 20, mỗi depth thử class_weight None và balanced. Macro-F1 lần lượt 0,8627 / 0,7967 / 0,8491 / 0,7933; recall HIGH 0,5878 / 0,9262 / 0,6514 / 0,8499.
- Random Forest 48 cây, sâu 10, min_samples_leaf 10, class_weight None hoặc balanced_subsample: macro-F1 0,8976 / 0,8830; recall HIGH 0,6768 / 0,8601.

Tiêu chí chốt trước test: **macro-F1 + 0,25×recall HIGH − 0,02×số đợt HIGH sai mỗi side-minute**. Chọn **forest-48-d10-None** (score 1,05427); bản balanced có recall cao hơn nhưng bất lợi theo tiêu chí tổng hợp đã chốt. Không chỉ chọn accuracy. Chi tiết mọi ứng viên trong `selection-frozen.json`. Model/schema đã lưu trước khi mở test để đánh giá; không refit lên train+validation hoặc tuning lại sau test.

Model `.local/ai/synthetic-v1/model.joblib`, 1.547.595 byte. SHA-256: `55b0f114aab6890a0f40b29dd5f9ea89650163b8d03613a619b985df7a7837fa`. NumPy 2.2.6, SciPy 1.15.3, scikit-learn 1.6.1, joblib 1.4.2, threadpoolctl 3.6.0, Python 3.11.9. Chỉ load artifact tin cậy của dự án. Predict_proba là **điểm mô hình**, không là xác suất va chạm được hiệu chuẩn.

## Kết quả theo hàng READY

Mỗi split validation/test có 17.200 hàng nhãn, 800 hàng đầu warm-up UNKNOWN; báo classifier trên 16.400 hàng READY (**coverage 95,3488%**). UNKNOWN không tự chuyển thành NONE. Event recall bên dưới vẫn tính cả đoạn có nhãn để không che đợt bị bỏ lỡ. Ma trận: hàng nhãn thật, cột dự đoán, thứ tự NONE/MONITOR/HIGH.

Validation:

- NONE: precision 0,9648; recall 1,0000; F1 0,9821; support 12.379.
- MONITOR: precision 0,9960; recall 0,8975; F1 0,9442; support 3.628.
- HIGH: precision 0,8837; recall 0,6768; F1 0,7666; support 393.
- Macro-F1 **0,8976**, accuracy 0,9696.

```text
[[12379,    0,   0],
 [  337, 3256,  35],
 [  114,   13, 266]]
```

Test (đánh giá sau đóng băng):

- NONE: precision 0,9681; recall 1,0000; F1 0,9838; support 12.764.
- MONITOR: precision 0,9942; recall 0,8964; F1 0,9427; support 3.223.
- HIGH: precision 0,9065; recall 0,6804; F1 0,7773; support 413.
- Macro-F1 **0,9013**, accuracy 0,9716.

```text
[[12764,    0,   0],
 [  305, 2889,  29],
 [  115,   17, 281]]
```

**Bản luật offline**, cùng nhãn/timestamp/mask READY: validation macro-F1 0,8475 / recall HIGH 0,4529; test 0,8550 / 0,4794. Đây là bản port PC với clock cảm biến, float Python và tính kết quả tại mốc nhãn 50 ms; không phải bằng chứng ESP32 chạy toàn test hoặc parity bit-for-bit với firmware.

## Đánh giá theo đợt và thời điểm

Một đợt là chuỗi HIGH liên tiếp cùng session/side, cách nhau không quá 50 ms; bất kỳ lớp khác, UNKNOWN hoặc gap lớn hơn tách đợt. Một đợt oracle được bắt nếu có đợt dự đoán giao thời gian. Một đợt dự đoán là sai nếu không giao bất kỳ HIGH thật nào. Không đếm mỗi dòng là một sự kiện. Rate chia cho **side-minute** = số hàng nhãn ×0,05/60, gồm warm-up; hai bên tạo hai cơ hội mỗi thời điểm. Muốn tính trên phút đồng hồ cho cả hai bên, nhân rate này với 2.

- Validation AI: bắt **6/8** đợt, 17 đợt dự đoán, **9 đợt sai**, **0,6279/side-minute**. Bản luật offline: 6/8, 0 đợt sai.
- Test AI: bắt **6/8** đợt, 15 đợt dự đoán, **8 đợt sai**, **0,5581/side-minute** (1,1163/phút đồng hồ cả hai bên). Bản luật offline: 6/8, 0 đợt sai; dù vẫn có 1 hàng HIGH sai riêng lẻ trong đợt có giao nhãn, không gọi đây là không có false positive theo hàng.
- Với sáu đợt test được bắt, `alert − oracle HIGH onset` (giây): **−0,30; +0,35; −0,05; −0,15; +0,20; +0,30**. `alert − thời điểm overlap đầu tiên` tương ứng: **−2,790; −2,110; −2,530; −2,620; −2,265; −2,155**. Số âm là sớm hơn; không tính latency/lead cho hai đợt bị bỏ lỡ.

Đo thời điểm lấy **đầu đợt dự đoán giao với đợt oracle**, cho phép đầu đợt sớm hơn onset. Chốt báo cáo đã sửa cách lấy đầu đợt và phân nhóm `no_maneuver` sau lượt train; không thay feature/model/tiêu chí chọn. Báo cáo đánh giá cuối tại `.local/ai/reevaluation-2026-11-19-r2/`; giữ report huấn luyện ban đầu để truy vết.

Trước khi chuyển hướng thực sự bắt đầu: validation có 12 hàng HIGH, test 9, **recall HIGH đều 0**. Sau bắt đầu: recall 0,6982 / 0,6955. Phiên không chuyển hướng có support HIGH 0 nên recall 0 do quy ước zero_division, không diễn giải là đo khả năng bắt HIGH. Nhãn tương lai có thể dự báo cú rẽ chưa có dấu hiệu trong radar/IMU; không thêm thông tin tương lai để làm điểm đẹp hơn.

Chi tiết precision/recall/F1, confusion matrix theo **từng phiên, kịch bản, pha**, cùng prediction theo timestamp/side, được lưu trong report JSON và validation/test-predictions.csv. Không commit model/cache/dataset này mặc định.

## Giới hạn và bước tiếp theo

Bổ sung trực quan hóa và đối chiếu RESULT thật trên toàn split test được ghi riêng trong [báo cáo timeline](../testing/timeline-comparison-2026-11-19.md). Model/bộ luật vẫn giữ nguyên; báo cáo đó dùng mốc có nhãn chung và độ phủ, không dùng mức đồng ý như độ chính xác. Các số đánh giá offline ở trên là bằng chứng của lượt huấn luyện đóng băng, không tự đổi thành số đo toàn firmware.

Recall HIGH 68% theo hàng, bỏ lỡ 2/8 đợt và còn nhiều cảnh báo sai: chưa đủ cho sản phẩm cảnh báo an toàn. Synthetic cùng generator/họ kịch bản không chứng minh hiệu quả ngoài đường. Association/radar noise/dropout/IMU bias/mount chưa hiệu chỉnh bằng cảm biến thật. Chưa đánh giá calibrated probability, ngoài phân phối, người lái/xe/đường khác hoặc thiết bị thực.

Ưu tiên thu log radar–IMU thực đồng bộ, xác nhận mount/scale, xây nhãn độc lập và bộ test mới. Nếu thay model sau khi xem test v1, phải công bố test đã dùng và có holdout mới; không tiếp tục báo test v1 là độc lập. Không đưa model này lên ESP32 hoặc thay cảnh báo firmware trong phạm vi bàn giao này.
