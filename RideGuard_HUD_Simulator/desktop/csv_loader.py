"""Multi-format CSV adapter for RideGuard_HUD_Simulator.

Supported CSV schemas (auto-detected strictly from real column headers):
  1. Synchronized ESP32 log (`dongbo_*.csv`, 30-31 columns):
     t_us, iok, ax_g..gz_dps, temp_C, rframe, rnew, n, t1_id..t3_ang, alarm
  2. Radar-only log (`radar_recorded_excerpt.csv`, `*_dual.csv`):
     [radar_id,] [pc_time,] ms, frame, id, huong, y_m, v_kmh, goc, [cao_toc, lien_ket, ton_tai, x_m, fwd_m]
     (Multiple rows with the same timestamp/frame are grouped into ONE multi-target radar frame!)
  3. IMU-only log (`imu_bmi160_*.csv`, `imu14-v1/*.csv`):
     timestamp_us, ..., ax_g, ay_g, az_g, gx_dps, gy_dps, gz_dps, [temperature_C]
  4. Generic radar/IMU CSV with standard timestamp columns (`t_us`, `timestamp_us`, `ms`, `t_ms`, `timestamp_ms`, `time_s`)
     or without timestamp ONLY when user explicitly specifies `assumed_hz`.
"""
from __future__ import annotations

import csv
import math
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from protocol import ImuSample, MAX_TARGETS, RadarTarget


class CsvFormatError(ValueError):
    """Raised when a CSV file is malformed or has invalid timestamps/values."""


class MissingTimestampError(CsvFormatError):
    """Raised when a CSV has no timestamp column and assumed_hz was not provided."""


@dataclass(frozen=True)
class ReplayEvent:
    timestamp_us: int          # Relative to dataset start (starts at 0 us)
    raw_timestamp_us: int
    kind: str                  # "RADAR" or "IMU"
    radar_targets: Tuple[RadarTarget, ...] = ()
    imu_sample: Optional[ImuSample] = None
    ground_truth_label: Optional[str] = None
    frame_id: Optional[int] = None


@dataclass
class ReplayDataset:
    file_path: str
    adapter_name: str
    columns: List[str]
    events: List[ReplayEvent]
    radar_frame_count: int
    imu_sample_count: int
    duration_us: int
    assumed_timing: bool = False
    assumed_hz: Optional[float] = None
    warnings: List[str] = field(default_factory=list)
    has_ground_truth: bool = False

    @property
    def filename(self) -> str:
        return os.path.basename(self.file_path)

    @property
    def duration_s(self) -> float:
        return self.duration_us / 1_000_000.0


def _parse_float(raw: Optional[str], field_name: str, row_idx: int) -> float:
    if raw is None or raw.strip() == "":
        raise CsvFormatError(f"Dòng {row_idx}: thiếu giá trị cột '{field_name}'")
    try:
        val = float(raw.strip())
    except ValueError as exc:
        raise CsvFormatError(f"Dòng {row_idx}: giá trị không phải số ở cột '{field_name}': {raw!r}") from exc
    if not math.isfinite(val):
        raise CsvFormatError(f"Dòng {row_idx}: giá trị NaN/Inf ở cột '{field_name}'")
    return val


def _parse_int(raw: Optional[str], field_name: str, row_idx: int) -> int:
    val = _parse_float(raw, field_name, row_idx)
    return int(round(val))


def _parse_dir(raw: Optional[str], angle_deg: int) -> int:
    if raw is None or raw.strip() == "":
        return 1 if angle_deg <= 0 else 2
    s = raw.strip().lower()
    if s in ("1", "trai", "left", "l"):
        return 1
    if s in ("2", "phai", "right", "r"):
        return 2
    return 1 if angle_deg <= 0 else 2


def _extract_timestamp_us(row: Dict[str, str], columns_set: set, row_idx: int,
                          assumed_hz: Optional[float], sample_ordinal: int) -> Tuple[int, bool]:
    if "t_us" in columns_set:
        val = _parse_float(row.get("t_us"), "t_us", row_idx)
        if val < 0:
            raise CsvFormatError(f"Dòng {row_idx}: timestamp âm (t_us={val})")
        return int(round(val)), False
    if "timestamp_us" in columns_set:
        val = _parse_float(row.get("timestamp_us"), "timestamp_us", row_idx)
        if val < 0:
            raise CsvFormatError(f"Dòng {row_idx}: timestamp âm (timestamp_us={val})")
        return int(round(val)), False
    for ms_col in ("ms", "t_ms", "timestamp_ms", "time_ms"):
        if ms_col in columns_set:
            val = _parse_float(row.get(ms_col), ms_col, row_idx)
            if val < 0:
                raise CsvFormatError(f"Dòng {row_idx}: timestamp âm ({ms_col}={val})")
            return int(round(val * 1000.0)), False
    for s_col in ("t_s", "time_s", "timestamp_s", "timestamp"):
        if s_col in columns_set:
            val = _parse_float(row.get(s_col), s_col, row_idx)
            if val < 0:
                raise CsvFormatError(f"Dòng {row_idx}: timestamp âm ({s_col}={val})")
            return int(round(val * 1_000_000.0)), False

    if assumed_hz is None or assumed_hz <= 0:
        raise MissingTimestampError(
            "CSV không có cột timestamp (t_us / timestamp_us / ms / t_ms / time_s). "
            "Vui lòng nhập tần số lấy mẫu giả định (Hz) trước khi phát lại."
        )
    return int(round((sample_ordinal / assumed_hz) * 1_000_000.0)), True


def _extract_label(row: Dict[str, str], cols: set) -> Optional[str]:
    for c in ("label", "risk_label", "gt_label", "ground_truth", "alarm"):
        if c in cols and row.get(c, "").strip() != "":
            return row[c].strip()
    return None


def load_csv_dataset(
    file_path: str,
    assumed_hz: Optional[float] = None,
    radar_side_filter: Optional[str] = None,
) -> ReplayDataset:
    if not os.path.isfile(file_path):
        raise CsvFormatError(f"Không tìm thấy file CSV: {file_path}")

    with open(file_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise CsvFormatError("File CSV rỗng hoặc không có dòng tiêu đề cột.")
        columns = [c.strip() for c in reader.fieldnames if c is not None]
        cols = set(columns)
        raw_rows = list(reader)

    if not raw_rows:
        raise CsvFormatError("File CSV không có dòng dữ liệu nào.")

    # Normalize keys for whitespace safety
    rows: List[Dict[str, str]] = [
        {(k.strip() if k else ""): (v.strip() if isinstance(v, str) else "") for k, v in r.items()}
        for r in raw_rows
        if any(isinstance(v, str) and v.strip() != "" for v in r.values())
    ]
    if not rows:
        raise CsvFormatError("File CSV chỉ chứa các dòng trống.")

    # Format 1: Synchronized ESP32 CSV (dongbo_*.csv)
    is_sync_esp32 = (
        {"ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps", "rframe", "n"}.issubset(cols)
        and "t1_y_m" in cols
    )
    # Format 2: Radar-only CSV (recorded excerpt / dual / generic radar)
    has_radar_cols = ("y_m" in cols or "distance_m" in cols or "distance" in cols) and (
        "goc" in cols or "angle_deg" in cols or "angle" in cols or "ang" in cols
    )
    # Format 3: IMU-only CSV
    has_imu_cols = {"ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps"}.issubset(cols)

    events: List[ReplayEvent] = []
    warnings: List[str] = []
    assumed_used = False
    has_gt = False
    radar_frames = 0
    imu_samples = 0

    if is_sync_esp32:
        adapter_name = "ESP32 Synchronized (IMU + Radar)"
        prev_raw_ts: Optional[int] = None
        last_rframe: Optional[int] = None

        for idx, row in enumerate(rows, start=2):
            raw_ts, used_assumed = _extract_timestamp_us(row, cols, idx, assumed_hz, idx - 2)
            assumed_used = assumed_used or used_assumed
            if prev_raw_ts is not None and raw_ts < prev_raw_ts:
                raise CsvFormatError(
                    f"Dòng {idx}: timestamp đi ngược ({raw_ts} < {prev_raw_ts}). Dataset không hợp lệ."
                )
            prev_raw_ts = raw_ts
            gt = _extract_label(row, cols)
            if gt is not None:
                has_gt = True

            iok = _parse_int(row.get("iok", "1"), "iok", idx)
            if iok == 1:
                imu = ImuSample(
                    ax_g=_parse_float(row["ax_g"], "ax_g", idx),
                    ay_g=_parse_float(row["ay_g"], "ay_g", idx),
                    az_g=_parse_float(row["az_g"], "az_g", idx),
                    gx_dps=_parse_float(row["gx_dps"], "gx_dps", idx),
                    gy_dps=_parse_float(row["gy_dps"], "gy_dps", idx),
                    gz_dps=_parse_float(row["gz_dps"], "gz_dps", idx),
                    temp_c=_parse_float(row.get("temp_C", "25.0"), "temp_C", idx) if "temp_C" in cols else 25.0,
                )
                events.append(ReplayEvent(
                    timestamp_us=0,
                    raw_timestamp_us=raw_ts,
                    kind="IMU",
                    imu_sample=imu,
                    ground_truth_label=gt,
                ))
                imu_samples += 1

            rframe = _parse_int(row["rframe"], "rframe", idx)
            rnew = _parse_int(row.get("rnew", "0"), "rnew", idx) if "rnew" in cols else (1 if rframe != last_rframe else 0)
            if rframe > 0 and (rnew == 1 or rframe != last_rframe):
                last_rframe = rframe
                n_tgt = _parse_int(row["n"], "n", idx)
                n_tgt = max(0, min(n_tgt, 3))
                tgts: List[RadarTarget] = []
                for k in range(1, n_tgt + 1):
                    y_val = _parse_float(row.get(f"t{k}_y_m", "0"), f"t{k}_y_m", idx)
                    if y_val <= 0:
                        continue
                    ang_val = _parse_int(row.get(f"t{k}_ang", "0"), f"t{k}_ang", idx)
                    tgts.append(RadarTarget(
                        target_id=_parse_int(row.get(f"t{k}_id", str(k)), f"t{k}_id", idx),
                        direction=_parse_dir(row.get(f"t{k}_dir"), ang_val),
                        y_m=y_val,
                        v_kmh=_parse_float(row.get(f"t{k}_v_kmh", "0"), f"t{k}_v_kmh", idx),
                        angle_deg=ang_val,
                        associated=1,
                        duration_frames=1,
                    ))
                events.append(ReplayEvent(
                    timestamp_us=0,
                    raw_timestamp_us=raw_ts,
                    kind="RADAR",
                    radar_targets=tuple(tgts),
                    ground_truth_label=gt,
                    frame_id=rframe,
                ))
                radar_frames += 1

    elif has_radar_cols:
        adapter_name = "LD2417 Radar CSV (Dual/Single)" if "radar_id" in cols else "LD2417 Radar CSV"
        warnings.append("CSV không chứa dữ liệu IMU: chỉ phát lại luồng Radar (AI dùng mặc định IMU tĩnh nếu bật AI Mode).")
        y_col = "y_m" if "y_m" in cols else ("distance_m" if "distance_m" in cols else "distance")
        ang_col = "goc" if "goc" in cols else ("angle_deg" if "angle_deg" in cols else ("angle" if "angle" in cols else "ang"))
        v_col = "v_kmh" if "v_kmh" in cols else ("speed_kmh" if "speed_kmh" in cols else ("velocity" if "velocity" in cols else None))
        id_col = "id" if "id" in cols else ("target_id" if "target_id" in cols else None)
        dir_col = "huong" if "huong" in cols else ("dir" if "dir" in cols else None)
        assoc_col = "lien_ket" if "lien_ket" in cols else ("associated" if "associated" in cols else None)
        dur_col = "ton_tai" if "ton_tai" in cols else ("duration_frames" if "duration_frames" in cols else None)

        # Group multiple rows sharing the SAME timestamp (and frame) into ONE multi-target radar frame!
        grouped: List[Tuple[int, Optional[int], List[RadarTarget], Optional[str]]] = []
        prev_raw_ts: Optional[int] = None

        for idx, row in enumerate(rows, start=2):
            if radar_side_filter and "radar_id" in cols:
                if row.get("radar_id", "").upper() != radar_side_filter.upper():
                    continue
            raw_ts, used_assumed = _extract_timestamp_us(row, cols, idx, assumed_hz, idx - 2)
            assumed_used = assumed_used or used_assumed
            if prev_raw_ts is not None and raw_ts < prev_raw_ts:
                raise CsvFormatError(
                    f"Dòng {idx}: timestamp đi ngược ({raw_ts} < {prev_raw_ts}). Dataset không hợp lệ."
                )
            prev_raw_ts = raw_ts

            frame_id = _parse_int(row["frame"], "frame", idx) if "frame" in cols and row.get("frame") else None
            gt = _extract_label(row, cols)
            if gt is not None:
                has_gt = True

            y_raw = row.get(y_col, "")
            tgt: Optional[RadarTarget] = None
            if y_raw != "":
                y_val = _parse_float(y_raw, y_col, idx)
                if y_val > 0.0:
                    ang_val = _parse_int(row.get(ang_col, "0"), ang_col, idx)
                    v_val = _parse_float(row.get(v_col, "0"), v_col, idx) if v_col and row.get(v_col) else 0.0
                    tid = _parse_int(row.get(id_col, "1"), id_col, idx) if id_col and row.get(id_col) else 1
                    assoc = _parse_int(row.get(assoc_col, "1"), assoc_col, idx) if assoc_col and row.get(assoc_col) else 1
                    dur = _parse_int(row.get(dur_col, "1"), dur_col, idx) if dur_col and row.get(dur_col) else 1
                    xm = _parse_float(row["x_m"], "x_m", idx) if "x_m" in cols and row.get("x_m") else None
                    fm = _parse_float(row["fwd_m"], "fwd_m", idx) if "fwd_m" in cols and row.get("fwd_m") else None
                    tgt = RadarTarget(
                        target_id=tid,
                        direction=_parse_dir(row.get(dir_col) if dir_col else None, ang_val),
                        y_m=y_val,
                        v_kmh=v_val,
                        angle_deg=ang_val,
                        associated=assoc,
                        duration_frames=dur,
                        x_m=xm,
                        fwd_m=fm,
                    )

            if grouped and grouped[-1][0] == raw_ts and (frame_id is None or grouped[-1][1] == frame_id):
                if tgt is not None and len(grouped[-1][2]) < MAX_TARGETS:
                    grouped[-1][2].append(tgt)
            else:
                grouped.append((raw_ts, frame_id, [tgt] if tgt is not None else [], gt))

        for raw_ts, frame_id, tgts, gt in grouped:
            events.append(ReplayEvent(
                timestamp_us=0,
                raw_timestamp_us=raw_ts,
                kind="RADAR",
                radar_targets=tuple(tgts),
                ground_truth_label=gt,
                frame_id=frame_id,
            ))
            radar_frames += 1

    elif has_imu_cols:
        adapter_name = "IMU-Only CSV (LSM6DS3 / BMI160)"
        warnings.append("CSV chỉ chứa dữ liệu IMU, không có dữ liệu Radar: HUD sẽ không tự tạo phương tiện giả.")
        prev_raw_ts: Optional[int] = None
        for idx, row in enumerate(rows, start=2):
            raw_ts, used_assumed = _extract_timestamp_us(row, cols, idx, assumed_hz, idx - 2)
            assumed_used = assumed_used or used_assumed
            if prev_raw_ts is not None and raw_ts < prev_raw_ts:
                raise CsvFormatError(
                    f"Dòng {idx}: timestamp đi ngược ({raw_ts} < {prev_raw_ts}). Dataset không hợp lệ."
                )
            prev_raw_ts = raw_ts
            temp_col = "temperature_C" if "temperature_C" in cols else ("temp_C" if "temp_C" in cols else None)
            imu = ImuSample(
                ax_g=_parse_float(row["ax_g"], "ax_g", idx),
                ay_g=_parse_float(row["ay_g"], "ay_g", idx),
                az_g=_parse_float(row["az_g"], "az_g", idx),
                gx_dps=_parse_float(row["gx_dps"], "gx_dps", idx),
                gy_dps=_parse_float(row["gy_dps"], "gy_dps", idx),
                gz_dps=_parse_float(row["gz_dps"], "gz_dps", idx),
                temp_c=_parse_float(row[temp_col], temp_col, idx) if temp_col and row.get(temp_col) else 25.0,
            )
            events.append(ReplayEvent(
                timestamp_us=0,
                raw_timestamp_us=raw_ts,
                kind="IMU",
                imu_sample=imu,
                ground_truth_label=_extract_label(row, cols),
            ))
            imu_samples += 1
    else:
        raise CsvFormatError(
            f"Không nhận diện được cấu trúc cột CSV hợp lệ (các cột hiện có: {', '.join(columns)}). "
            "Cần cột Radar (y_m + goc/angle_deg) hoặc IMU (ax_g..gz_dps) hoặc file đồng bộ ESP32."
        )

    if not events:
        raise CsvFormatError("Không trích xuất được mẫu radar/IMU hợp lệ nào từ file CSV.")

    # Normalize timestamps relative to t0 = 0 us while preserving exact inter-sample intervals
    events.sort(key=lambda e: (e.raw_timestamp_us, 0 if e.kind == "IMU" else 1))
    t0 = events[0].raw_timestamp_us
    normalized = [
        ReplayEvent(
            timestamp_us=e.raw_timestamp_us - t0,
            raw_timestamp_us=e.raw_timestamp_us,
            kind=e.kind,
            radar_targets=e.radar_targets,
            imu_sample=e.imu_sample,
            ground_truth_label=e.ground_truth_label,
            frame_id=e.frame_id,
        )
        for e in events
    ]
    duration_us = normalized[-1].timestamp_us
    if assumed_used:
        warnings.append(f"CẢNH BÁO: CSV thiếu cột timestamp — đang phát lại theo tần số giả định {assumed_hz:.1f} Hz.")

    return ReplayDataset(
        file_path=file_path,
        adapter_name=adapter_name,
        columns=columns,
        events=normalized,
        radar_frame_count=radar_frames,
        imu_sample_count=imu_samples,
        duration_us=duration_us,
        assumed_timing=assumed_used,
        assumed_hz=assumed_hz if assumed_used else None,
        warnings=warnings,
        has_ground_truth=has_gt,
    )
