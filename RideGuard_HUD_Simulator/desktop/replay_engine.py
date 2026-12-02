"""Realtime monotonic replay engine and PC-side predicted HUD tracker.

Uses time.perf_counter() anchoring so inter-frame timing matches the dataset's
original timestamps with zero cumulative drift across pause, resume, speed
changes (0.5x / 1x / 2x), and restart.
"""
from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from csv_loader import ReplayDataset, ReplayEvent
from protocol import (
    EspHudTarget,
    RadarTarget,
    encode_imu,
    encode_radar,
)


class HudPreviewTracker:
    """PC-side mirror of firmware HudRenderer for offline HUD preview.

    Clearly labeled in UI as PREDICTED preview when ESP32 is not connected.
    """

    EGO_X = 120
    EGO_Y = 44
    TARGET_Y_MIN = 84
    TARGET_Y_MAX = 216
    TARGET_X_MIN = 26
    TARGET_X_MAX = 214
    MAX_RANGE_M = 25.0
    MIN_RANGE_M = 0.5
    MAX_LATERAL_M = 5.5
    TRACK_TIMEOUT_MS = 650
    MAX_EXTRAP_MS = 160
    EMA_ALPHA = 0.38
    REUSE_JUMP_M = 6.0

    @dataclass
    class _Track:
        target_id: int
        raw_fwd_m: float
        raw_lat_m: float
        smooth_fwd_m: float
        smooth_lat_m: float
        vel_fwd_mps: float
        vel_lat_mps: float
        speed_kmh: float
        angle_deg: int
        last_update_ms: float

    def __init__(self, mount_offset_x: float = 0.0, mount_yaw_deg: float = 0.0):
        self.mount_offset_x = mount_offset_x
        self.mount_yaw_deg = mount_yaw_deg
        self._tracks: Dict[int, HudPreviewTracker._Track] = {}

    def reset(self) -> None:
        self._tracks.clear()

    def set_mount(self, offset_x: float, yaw_deg: float) -> None:
        self.mount_offset_x = offset_x
        self.mount_yaw_deg = yaw_deg

    @classmethod
    def map_lateral_to_x(cls, lat_m: float) -> int:
        clamped = max(-cls.MAX_LATERAL_M, min(cls.MAX_LATERAL_M, lat_m))
        norm = clamped / cls.MAX_LATERAL_M
        x = int(round(cls.EGO_X + norm * (cls.TARGET_X_MAX - cls.EGO_X)))
        return max(cls.TARGET_X_MIN, min(cls.TARGET_X_MAX, x))

    @classmethod
    def map_forward_to_y(cls, fwd_m: float) -> int:
        clamped = max(cls.MIN_RANGE_M, min(cls.MAX_RANGE_M, fwd_m))
        norm = (clamped - cls.MIN_RANGE_M) / (cls.MAX_RANGE_M - cls.MIN_RANGE_M)
        y = int(round(cls.TARGET_Y_MIN + norm * (cls.TARGET_Y_MAX - cls.TARGET_Y_MIN)))
        return max(cls.TARGET_Y_MIN, min(cls.TARGET_Y_MAX, y))

    def ingest_radar(self, targets: tuple[RadarTarget, ...], now_ms: float) -> None:
        for t in targets:
            if t.y_m <= 0.0 or t.y_m > 150.0:
                continue
            if t.x_m is not None and t.fwd_m is not None and self.mount_yaw_deg == 0.0:
                lat_m = self.mount_offset_x + t.x_m
                fwd_m = max(0.0, t.fwd_m)
            else:
                theta = math.radians(t.angle_deg + self.mount_yaw_deg)
                lat_m = self.mount_offset_x + t.y_m * math.sin(theta)
                fwd_m = max(0.0, t.y_m * math.cos(theta))

            existing = self._tracks.get(t.target_id)
            reused = existing is not None and (
                (now_ms - existing.last_update_ms) > self.TRACK_TIMEOUT_MS
                or abs(fwd_m - existing.raw_fwd_m) > self.REUSE_JUMP_M
                or abs(lat_m - existing.raw_lat_m) > self.REUSE_JUMP_M
            )
            if existing is None or reused:
                self._tracks[t.target_id] = self._Track(
                    target_id=t.target_id,
                    raw_fwd_m=fwd_m,
                    raw_lat_m=lat_m,
                    smooth_fwd_m=fwd_m,
                    smooth_lat_m=lat_m,
                    vel_fwd_mps=-(t.v_kmh / 3.6),
                    vel_lat_mps=0.0,
                    speed_kmh=t.v_kmh,
                    angle_deg=t.angle_deg,
                    last_update_ms=now_ms,
                )
            else:
                dt_s = (now_ms - existing.last_update_ms) / 1000.0
                if 0.005 < dt_s < 0.5:
                    existing.vel_fwd_mps = 0.5 * existing.vel_fwd_mps + 0.5 * ((fwd_m - existing.raw_fwd_m) / dt_s)
                    existing.vel_lat_mps = 0.5 * existing.vel_lat_mps + 0.5 * ((lat_m - existing.raw_lat_m) / dt_s)
                existing.raw_fwd_m = fwd_m
                existing.raw_lat_m = lat_m
                existing.smooth_fwd_m += self.EMA_ALPHA * (fwd_m - existing.smooth_fwd_m)
                existing.smooth_lat_m += self.EMA_ALPHA * (lat_m - existing.smooth_lat_m)
                existing.speed_kmh = t.v_kmh
                existing.angle_deg = t.angle_deg
                existing.last_update_ms = now_ms

        # Keep at most 4 closest active targets when crowded
        if len(self._tracks) > 4:
            ordered = sorted(self._tracks.values(), key=lambda tr: tr.smooth_fwd_m)[:4]
            self._tracks = {tr.target_id: tr for tr in ordered}

    def snapshot(self, now_ms: float) -> List[EspHudTarget]:
        expired = [tid for tid, tr in self._tracks.items() if (now_ms - tr.last_update_ms) > self.TRACK_TIMEOUT_MS]
        for tid in expired:
            del self._tracks[tid]
        out: List[EspHudTarget] = []
        for tr in sorted(self._tracks.values(), key=lambda x: x.smooth_fwd_m):
            age_ms = max(0.0, now_ms - tr.last_update_ms)
            extrap_s = min(age_ms, self.MAX_EXTRAP_MS) / 1000.0
            pred_fwd = max(self.MIN_RANGE_M, tr.smooth_fwd_m + tr.vel_fwd_mps * extrap_s * 0.5)
            pred_lat = tr.smooth_lat_m + tr.vel_lat_mps * extrap_s * 0.5
            if pred_fwd > self.MAX_RANGE_M:
                continue
            out.append(EspHudTarget(
                target_id=tr.target_id,
                hud_x=self.map_lateral_to_x(pred_lat),
                hud_y=self.map_forward_to_y(pred_fwd),
                fwd_m=pred_fwd,
                lat_m=pred_lat,
                v_kmh=tr.speed_kmh,
                angle_deg=tr.angle_deg,
            ))
        return out


@dataclass
class ReplayMetrics:
    state: str = "IDLE"              # IDLE, RUNNING, PAUSED, STOPPED, FINISHED
    speed: float = 1.0
    elapsed_us: int = 0
    duration_us: int = 0
    event_index: int = 0
    total_events: int = 0
    radar_sent: int = 0
    imu_sent: int = 0
    max_jitter_ms: float = 0.0
    last_gt_label: Optional[str] = None
    last_imu_summary: str = "Chưa có IMU"


class RealtimeReplayEngine:
    """Monotonic-clock CSV replay scheduler for independent Radar & IMU streams."""

    def __init__(
        self,
        send_packet: Callable[[str], None],
        on_event: Optional[Callable[[ReplayEvent, List[EspHudTarget]], None]] = None,
        on_finish: Optional[Callable[[], None]] = None,
        clock: Callable[[], float] = time.perf_counter,
        sleep_fn: Callable[[float], None] = time.sleep,
    ):
        self._send = send_packet
        self._on_event = on_event
        self._on_finish = on_finish
        self._clock = clock
        self._sleep = sleep_fn

        self._lock = threading.RLock()
        self._dataset: Optional[ReplayDataset] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_evt = threading.Event()
        self._pause_evt = threading.Event()
        self._wakeup_evt = threading.Event()

        self._speed = 1.0
        self._seq = 0
        self._index = 0
        self._anchor_ts_us = 0
        self._anchor_wall = 0.0
        self._state = "IDLE"
        self._radar_sent = 0
        self._imu_sent = 0
        self._max_jitter_ms = 0.0
        self._last_gt_label: Optional[str] = None
        self._last_imu_summary = "Chưa có IMU"
        self.preview_tracker = HudPreviewTracker()

    def load(self, dataset: ReplayDataset) -> None:
        self.stop()
        with self._lock:
            self._dataset = dataset
            self._index = 0
            self._anchor_ts_us = 0
            self._radar_sent = 0
            self._imu_sent = 0
            self._max_jitter_ms = 0.0
            self._last_gt_label = None
            self._last_imu_summary = "Chưa có IMU" if dataset.imu_sample_count == 0 else "Sẵn sàng"
            self._state = "IDLE"
            self.preview_tracker.reset()

    def start(self) -> bool:
        with self._lock:
            if self._dataset is None or not self._dataset.events:
                return False
            if self._state == "RUNNING":
                return True
            if self._state == "PAUSED":
                self.resume()
                return True
            self._index = 0
            self._seq = 0
            self._radar_sent = 0
            self._imu_sent = 0
            self._max_jitter_ms = 0.0
            self._anchor_ts_us = 0
            self._anchor_wall = self._clock()
            self._state = "RUNNING"
            self.preview_tracker.reset()
            self._stop_evt.clear()
            self._pause_evt.clear()
            self._wakeup_evt.clear()
            self._thread = threading.Thread(target=self._run_loop, name="ReplayEngine", daemon=True)
            self._thread.start()
            return True

    def pause(self) -> None:
        with self._lock:
            if self._state != "RUNNING":
                return
            self._anchor_ts_us = self._current_virtual_ts_locked()
            self._state = "PAUSED"
            self._pause_evt.set()
            self._wakeup_evt.set()

    def resume(self) -> None:
        with self._lock:
            if self._state != "PAUSED":
                return
            self._anchor_wall = self._clock()
            self._state = "RUNNING"
            self._pause_evt.clear()
            self._wakeup_evt.set()

    def stop(self) -> None:
        thread = None
        with self._lock:
            self._stop_evt.set()
            self._pause_evt.clear()
            self._wakeup_evt.set()
            thread = self._thread
            if self._state in ("RUNNING", "PAUSED"):
                self._state = "STOPPED"
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.5)
        with self._lock:
            self._thread = None
            self._index = 0
            self._anchor_ts_us = 0
            self.preview_tracker.reset()

    def restart(self) -> bool:
        self.stop()
        return self.start()

    def set_speed(self, speed: float) -> None:
        if speed <= 0:
            raise ValueError("Tốc độ phát phải > 0")
        with self._lock:
            if self._state == "RUNNING":
                self._anchor_ts_us = self._current_virtual_ts_locked()
                self._anchor_wall = self._clock()
            self._speed = float(speed)
            self._wakeup_evt.set()

    def _current_virtual_ts_locked(self) -> int:
        if self._state == "RUNNING":
            dt_s = max(0.0, self._clock() - self._anchor_wall)
            return self._anchor_ts_us + int(round(dt_s * 1_000_000.0 * self._speed))
        return self._anchor_ts_us

    def metrics(self) -> ReplayMetrics:
        with self._lock:
            dur = self._dataset.duration_us if self._dataset else 0
            total = len(self._dataset.events) if self._dataset else 0
            elapsed = min(dur, self._current_virtual_ts_locked()) if dur > 0 else 0
            return ReplayMetrics(
                state=self._state,
                speed=self._speed,
                elapsed_us=elapsed,
                duration_us=dur,
                event_index=self._index,
                total_events=total,
                radar_sent=self._radar_sent,
                imu_sent=self._imu_sent,
                max_jitter_ms=self._max_jitter_ms,
                last_gt_label=self._last_gt_label,
                last_imu_summary=self._last_imu_summary,
            )

    def _run_loop(self) -> None:
        while not self._stop_evt.is_set():
            if self._pause_evt.is_set():
                self._wakeup_evt.wait(timeout=0.05)
                self._wakeup_evt.clear()
                continue

            with self._lock:
                ds = self._dataset
                if ds is None or self._index >= len(ds.events):
                    self._state = "FINISHED"
                    self._anchor_ts_us = ds.duration_us if ds else 0
                    break
                ev = ds.events[self._index]
                speed = self._speed
                anchor_ts = self._anchor_ts_us
                anchor_wall = self._anchor_wall

            target_wall = anchor_wall + ((ev.timestamp_us - anchor_ts) / 1_000_000.0) / speed
            now_wall = self._clock()
            remaining = target_wall - now_wall

            if remaining > 0.002:
                # Sleep in short bounded intervals so pause/stop/speed changes stay instant
                wait_s = min(remaining - 0.001, 0.02) if remaining > 0.005 else remaining
                self._wakeup_evt.wait(timeout=max(0.0005, wait_s))
                self._wakeup_evt.clear()
                continue
            elif remaining > 0.0:
                self._sleep(remaining)

            if self._stop_evt.is_set() or self._pause_evt.is_set():
                continue

            actual_wall = self._clock()
            jitter_ms = abs((actual_wall - target_wall) * 1000.0)

            with self._lock:
                if self._state != "RUNNING" or self._dataset is None or self._index >= len(self._dataset.events):
                    continue
                ev = self._dataset.events[self._index]
                self._index += 1
                self._seq += 1
                seq = self._seq
                if jitter_ms > self._max_jitter_ms:
                    self._max_jitter_ms = jitter_ms
                if ev.ground_truth_label is not None:
                    self._last_gt_label = ev.ground_truth_label

                sim_ms = ev.timestamp_us / 1000.0
                if ev.kind == "RADAR":
                    pkt = encode_radar(seq, ev.timestamp_us, list(ev.radar_targets))
                    self._radar_sent += 1
                    self.preview_tracker.ingest_radar(ev.radar_targets, sim_ms)
                else:
                    assert ev.imu_sample is not None
                    pkt = encode_imu(seq, ev.timestamp_us, ev.imu_sample)
                    self._imu_sent += 1
                    self._last_imu_summary = (
                        f"a=({ev.imu_sample.ax_g:+.2f},{ev.imu_sample.ay_g:+.2f},{ev.imu_sample.az_g:+.2f})g "
                        f"gz={ev.imu_sample.gz_dps:+.1f}°/s"
                    )
                preview_targets = self.preview_tracker.snapshot(sim_ms)

            try:
                self._send(pkt)
            except Exception:
                # Keep replay engine resilient; serial manager reports disconnect cleanly
                pass
            if self._on_event:
                self._on_event(ev, preview_targets)

        if not self._stop_evt.is_set() and self._on_finish:
            self._on_finish()
