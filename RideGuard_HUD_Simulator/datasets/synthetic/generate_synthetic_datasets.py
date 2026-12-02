#!/usr/bin/env python3
"""Generate clearly labeled SYNTHETIC test datasets for RideGuard_HUD_Simulator.

NOTE: These files are SYNTHETIC SIMULATION DATASETS (not real road recordings).
They are stored strictly under `datasets/synthetic/` for testing HUD scenarios.
"""
from __future__ import annotations

import csv
import math
import os

OUT_DIR = os.path.dirname(os.path.abspath(__file__))


def generate_center_approach() -> str:
    path = os.path.join(OUT_DIR, "synthetic_center_approach.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ms", "frame", "id", "huong", "y_m", "v_kmh", "goc", "lien_ket", "ton_tai", "x_m", "fwd_m", "label"])
        for i in range(60):
            ms = i * 65
            y_m = max(2.5, 22.0 - i * 0.32)
            w.writerow([ms, i + 1, 11, "trai", f"{y_m:.2f}", "18.00", 0, 1, i + 1, "0.00", f"{y_m:.2f}", "MONITOR" if y_m < 10 else "NONE"])
    return path


def generate_multi_vehicle_sync_imu_radar() -> str:
    """Synchronized 100 Hz IMU + ~15.4 Hz multi-target Radar (ESP32 dongbo schema)."""
    path = os.path.join(OUT_DIR, "synthetic_sync_multi_lane_change.csv")
    header = [
        "pc_time", "t_us", "iok", "ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps", "temp_C",
        "rframe", "rnew", "rage_ms", "n",
        "t1_id", "t1_dir", "t1_y_m", "t1_v_kmh", "t1_ang",
        "t2_id", "t2_dir", "t2_y_m", "t2_v_kmh", "t2_ang",
        "t3_id", "t3_dir", "t3_y_m", "t3_v_kmh", "t3_ang",
        "alarm",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        rframe = 0
        for step in range(400):  # 4.0 seconds @ 100 Hz
            t_us = step * 10000
            t_s = t_us / 1e6
            # Simulate motorcycle steering left between t=1.5s and t=2.5s
            turning = 1.5 <= t_s <= 2.5
            gz = -18.0 * math.sin(math.pi * (t_s - 1.5)) if turning else 0.2
            ay = -0.22 * math.sin(math.pi * (t_s - 1.5)) if turning else 0.01
            rnew = 1 if (step % 6 == 0) else 0
            if rnew:
                rframe += 1

            # Vehicle 1 (left rear, approaching 18m -> 4m, drops out at t > 3.2s)
            v1_active = t_s <= 3.2
            y1 = max(3.5, 18.0 - t_s * 4.5)
            # Vehicle 2 (right rear, receding 8m -> 20m)
            y2 = 8.0 + t_s * 3.0

            if v1_active:
                n = 2
                t1 = [21, 1, f"{y1:.2f}", "16.20", -16]
                t2 = [22, 2, f"{y2:.2f}", "0.00", 14]
            else:
                n = 1
                t1 = [22, 2, f"{y2:.2f}", "0.00", 14]
                t2 = [0, 0, "0.00", "0.00", 0]
            t3 = [0, 0, "0.00", "0.00", 0]
            alarm = 2 if (v1_active and turning and y1 < 12.0) else (1 if (v1_active and y1 < 10.0) else 0)

            w.writerow([
                f"00:{t_s:05.2f}", t_us, 1,
                "0.0100", f"{ay:.4f}", "1.0000", "0.100", "0.100", f"{gz:.3f}", "30.50",
                rframe, rnew, 0 if rnew else (step % 6) * 10, n,
                *t1, *t2, *t3, alarm,
            ])
    return path


def generate_overtake_and_dropout() -> str:
    path = os.path.join(OUT_DIR, "synthetic_overtake_and_dropout.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ms", "frame", "id", "huong", "y_m", "v_kmh", "goc", "lien_ket", "ton_tai", "x_m", "fwd_m"])
        for i in range(40):
            ms = i * 65
            if i < 25:
                y_m = max(1.0, 14.0 - i * 0.52)
                ang = -12 - int(i * 1.4)
                rad = math.radians(ang)
                w.writerow([ms, i + 1, 31, "trai", f"{y_m:.2f}", "28.80", ang, 1, i + 1, f"{y_m * math.sin(rad):.2f}", f"{y_m * math.cos(rad):.2f}"])
            else:
                # Empty frames after target overtakes & exits FoV
                w.writerow([ms, i + 1, "", "", "", "", "", "", "", "", ""])
    return path


if __name__ == "__main__":
    files = [
        generate_center_approach(),
        generate_multi_vehicle_sync_imu_radar(),
        generate_overtake_and_dropout(),
    ]
    for p in files:
        print("Generated synthetic dataset:", p)
