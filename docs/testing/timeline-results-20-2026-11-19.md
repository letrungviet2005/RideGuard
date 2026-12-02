# So sánh 20 phiên test — model và bộ luật đóng băng

Nguồn luật: RESULT ESP32 thật. Mức đồng ý không phải độ chính xác. Lưới 50 ms, dung sai [-25,+25) ms; không nội suy qua gap.

Không đủ bằng chứng kết luận AI tốt hơn tổng thể hoặc ngoài thực tế. Số liệu dưới chỉ áp dụng dataset giả lập và mặt nạ chung có nhãn.

Mốc chung hợp lệ: 15770/16400.
- esp32: macro-F1 0.856085, HIGH recall 0.484262, bỏ sót HIGH 213 mốc, báo HIGH nhầm 1 mốc.
- ai: macro-F1 0.900891, HIGH recall 0.680387, bỏ sót HIGH 132 mốc, báo HIGH nhầm 29 mốc.

## RG10_00
Bất đồng 0/856 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1600 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1600 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG10_01
Bất đồng 0/918 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 50 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 50 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG10_02
Bất đồng 0/862 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1450 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1450 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG10_03
Bất đồng 21/918 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) 5450 ms; quan sát gốc 5440 ms; HIGH tổng 1650 ms; thiếu 50 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 50 ms.
- ai/left: HIGH đầu (lưới) 5000 ms; quan sát gốc 5000 ms; HIGH tổng 2700 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG10_04
Bất đồng 9/886 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 850 ms.
- esp32/right: HIGH đầu (lưới) 5450 ms; quan sát gốc 5455 ms; HIGH tổng 1750 ms; thiếu 850 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) 5300 ms; quan sát gốc 5300 ms; HIGH tổng 2200 ms; thiếu 1000 ms.

## RG10_05
Bất đồng 8/866 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1400 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1400 ms.
- ai/left: HIGH đầu (lưới) 7100 ms; quan sát gốc 7100 ms; HIGH tổng 400 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG10_06
Bất đồng 0/914 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 150 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 150 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG10_07
Bất đồng 0/872 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1400 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1400 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG10_08
Bất đồng 0/918 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 50 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 50 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG10_09
Bất đồng 18/918 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) 6450 ms; quan sát gốc 6435 ms; HIGH tổng 1650 ms; thiếu 50 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 50 ms.
- ai/left: HIGH đầu (lưới) 6050 ms; quan sát gốc 6050 ms; HIGH tổng 2550 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG11_00
Bất đồng 0/914 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 150 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 150 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG11_01
Bất đồng 0/864 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1350 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1350 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG11_02
Bất đồng 0/916 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 250 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 250 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG11_03
Bất đồng 13/916 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) 5400 ms; quan sát gốc 5400 ms; HIGH tổng 1900 ms; thiếu 100 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 100 ms.
- ai/left: HIGH đầu (lưới) 5050 ms; quan sát gốc 5050 ms; HIGH tổng 2550 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG11_04
Bất đồng 14/822 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 2450 ms.
- esp32/right: HIGH đầu (lưới) 5500 ms; quan sát gốc 5500 ms; HIGH tổng 1600 ms; thiếu 2450 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) 5200 ms; quan sát gốc 5200 ms; HIGH tổng 2300 ms; thiếu 1000 ms.

## RG11_05
Bất đồng 0/876 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1100 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1100 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG11_06
Bất đồng 0/856 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1600 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1600 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG11_07
Bất đồng 0/806 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 2800 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 2800 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG11_08
Bất đồng 0/848 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1800 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1800 ms.
- ai/left: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 1000 ms.

## RG11_09
Bất đồng 26/918 mốc có hai kết quả (không phải accuracy).
- esp32/left: HIGH đầu (lưới) 6400 ms; quan sát gốc 6385 ms; HIGH tổng 1500 ms; thiếu 50 ms.
- esp32/right: HIGH đầu (lưới) chưa quan sát; quan sát gốc chưa quan sát; HIGH tổng 0 ms; thiếu 50 ms.
- ai/left: HIGH đầu (lưới) 6000 ms; quan sát gốc 6000 ms; HIGH tổng 2400 ms; thiếu 1000 ms.
- ai/right: HIGH đầu (lưới) 8150 ms; quan sát gốc 8150 ms; HIGH tổng 400 ms; thiếu 1000 ms.
