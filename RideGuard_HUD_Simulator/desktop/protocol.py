"""Framing and CRC8-XOR protocol between Desktop Replay App and ESP32 HUD Simulator.

Every message is one ASCII line terminated by '\n':
    $<BODY>*<CRC8_HEX>\n

PC -> ESP32:
    $RADAR,<seq>,<ts_us>,<n>[,<id>,<dir>,<y_m>,<v_kmh>,<ang>,<assoc>,<dur>]...*<HH>
    $IMU,<seq>,<ts_us>,<ax_g>,<ay_g>,<az_g>,<gx_dps>,<gy_dps>,<gz_dps>,<temp_c>*<HH>
    $CTRL,<seq>,<ts_us>,<CMD>[,<arg1>[,<arg2>]]*<HH>

ESP32 -> PC:
    $ACK,<seq>,<ts_us>,<status>*<HH>
    $ERR,<seq>,<ts_us>,<reason>*<HH>
    $HUD,<seq>,<ts_us>,<ai_en>,<ai_lvl>,<pN>,<pM>,<pH>,<infer_us>,<render_us>,<n>[,<id>,<x>,<y>,<fwd>,<lat>,<v>,<ang>]...*<HH>
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Union

MAX_TARGETS = 4
AI_LEVEL_NAMES = {0: "NONE", 1: "MONITOR (VÀNG)", 2: "HIGH (ĐỎ)"}


@dataclass(frozen=True)
class RadarTarget:
    target_id: int
    direction: int        # 1 = left, 2 = right
    y_m: float            # radial distance (m)
    v_kmh: float          # radial speed (km/h)
    angle_deg: int        # signed degrees (negative = left, positive = right)
    associated: int = 1
    duration_frames: int = 1
    x_m: Optional[float] = None
    fwd_m: Optional[float] = None


@dataclass(frozen=True)
class ImuSample:
    ax_g: float
    ay_g: float
    az_g: float
    gx_dps: float
    gy_dps: float
    gz_dps: float
    temp_c: float = 25.0


@dataclass(frozen=True)
class AckMessage:
    seq: int
    ts_us: int
    status: str


@dataclass(frozen=True)
class ErrMessage:
    seq: int
    ts_us: int
    reason: str


@dataclass(frozen=True)
class EspHudTarget:
    target_id: int
    hud_x: int
    hud_y: int
    fwd_m: float
    lat_m: float
    v_kmh: float
    angle_deg: int


@dataclass(frozen=True)
class HudStateMessage:
    seq: int
    ts_us: int
    ai_enabled: bool
    ai_level: int
    prob_none: float
    prob_monitor: float
    prob_high: float
    infer_us: int
    render_us: int
    targets: List[EspHudTarget] = field(default_factory=list)


ParsedEspMessage = Union[AckMessage, ErrMessage, HudStateMessage]


def compute_crc8(body: str) -> int:
    crc = 0
    for ch in body.encode("ascii", errors="strict"):
        crc ^= ch
    return crc & 0xFF


def frame_body(body: str) -> str:
    crc = compute_crc8(body)
    return f"${body}*{crc:02X}\n"


def encode_radar(seq: int, ts_us: int, targets: List[RadarTarget]) -> str:
    clipped = targets[:MAX_TARGETS]
    parts = ["RADAR", str(int(seq)), str(int(ts_us)), str(len(clipped))]
    for t in clipped:
        parts.extend([
            str(int(t.target_id) & 0xFF),
            str(int(t.direction) & 0xFF),
            f"{t.y_m:.2f}",
            f"{t.v_kmh:.2f}",
            str(int(round(t.angle_deg))),
            str(1 if t.associated else 0),
            str(int(t.duration_frames) & 0xFF),
        ])
    return frame_body(",".join(parts))


def encode_imu(seq: int, ts_us: int, imu: ImuSample) -> str:
    body = (
        f"IMU,{int(seq)},{int(ts_us)},"
        f"{imu.ax_g:.4f},{imu.ay_g:.4f},{imu.az_g:.4f},"
        f"{imu.gx_dps:.3f},{imu.gy_dps:.3f},{imu.gz_dps:.3f},{imu.temp_c:.2f}"
    )
    return frame_body(body)


def encode_ctrl(seq: int, ts_us: int, cmd: str, arg1: str = "", arg2: str = "") -> str:
    parts = ["CTRL", str(int(seq)), str(int(ts_us)), cmd.strip().upper()]
    if arg1 != "":
        parts.append(str(arg1))
        if arg2 != "":
            parts.append(str(arg2))
    return frame_body(",".join(parts))


def verify_and_strip_frame(line: str) -> Optional[str]:
    text = line.strip()
    if len(text) < 6 or not text.startswith("$"):
        return None
    star_idx = text.rfind("*")
    if star_idx <= 1 or star_idx + 3 != len(text):
        return None
    body = text[1:star_idx]
    hex_crc = text[star_idx + 1:]
    try:
        expected = int(hex_crc, 16)
    except ValueError:
        return None
    try:
        actual = compute_crc8(body)
    except UnicodeEncodeError:
        return None
    if actual != expected:
        return None
    return body


def parse_esp32_frame(line: str) -> Optional[ParsedEspMessage]:
    body = verify_and_strip_frame(line)
    if body is None:
        return None
    tok = body.split(",")
    if len(tok) < 4:
        return None
    kind = tok[0]
    try:
        seq = int(tok[1])
        ts_us = int(tok[2])
        if kind == "ACK":
            return AckMessage(seq=seq, ts_us=ts_us, status=tok[3])
        if kind == "ERR":
            return ErrMessage(seq=seq, ts_us=ts_us, reason=tok[3])
        if kind == "HUD" and len(tok) >= 11:
            ai_en = tok[3] == "1"
            ai_lvl = int(tok[4])
            p_n = float(tok[5])
            p_m = float(tok[6])
            p_h = float(tok[7])
            infer_us = int(tok[8])
            render_us = int(tok[9])
            n_vis = int(tok[10])
            if n_vis < 0 or n_vis > MAX_TARGETS or len(tok) < 11 + n_vis * 7:
                return None
            targets: List[EspHudTarget] = []
            for i in range(n_vis):
                b = 11 + i * 7
                targets.append(EspHudTarget(
                    target_id=int(tok[b]),
                    hud_x=int(tok[b + 1]),
                    hud_y=int(tok[b + 2]),
                    fwd_m=float(tok[b + 3]),
                    lat_m=float(tok[b + 4]),
                    v_kmh=float(tok[b + 5]),
                    angle_deg=int(tok[b + 6]),
                ))
            return HudStateMessage(
                seq=seq,
                ts_us=ts_us,
                ai_enabled=ai_en,
                ai_level=ai_lvl,
                prob_none=p_n,
                prob_monitor=p_m,
                prob_high=p_h,
                infer_us=infer_us,
                render_us=render_us,
                targets=targets,
            )
    except (ValueError, IndexError):
        return None
    return None
