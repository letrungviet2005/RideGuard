"""Thread-safe USB Serial manager for ESP32 communication via pyserial."""
from __future__ import annotations

import threading
import time
from typing import Callable, List, Optional

try:
    import serial
    import serial.tools.list_ports
    PYSERIAL_AVAILABLE = True
except ImportError:
    serial = None  # type: ignore[assignment]
    PYSERIAL_AVAILABLE = False

from protocol import ParsedEspMessage, encode_ctrl, parse_esp32_frame


def list_com_ports() -> List[str]:
    if not PYSERIAL_AVAILABLE:
        return []
    ports = []
    for p in serial.tools.list_ports.comports():
        desc = f" — {p.description}" if p.description else ""
        ports.append(f"{p.device}{desc}")
    return ports


def extract_port_device(display_name: str) -> str:
    return display_name.split(" — ", 1)[0].strip()


class SerialManager:
    def __init__(
        self,
        on_message: Optional[Callable[[ParsedEspMessage], None]] = None,
        on_log: Optional[Callable[[str], None]] = None,
        on_disconnect: Optional[Callable[[str], None]] = None,
    ):
        self._on_message = on_message
        self._on_log = on_log
        self._on_disconnect = on_disconnect

        self._lock = threading.Lock()
        self._ser: Optional[serial.Serial] = None
        self._stop_evt = threading.Event()
        self._rx_thread: Optional[threading.Thread] = None
        self._ctrl_seq = 0
        self._port = ""
        self._baud = 460800

    @property
    def connected(self) -> bool:
        with self._lock:
            return self._ser is not None and self._ser.is_open

    def connect(self, port_display: str, baud: int = 460800) -> bool:
        self.disconnect()
        if not PYSERIAL_AVAILABLE:
            self._log("[SERIAL] Thiếu thư viện pyserial. Cài bằng: python -m pip install pyserial")
            return False
        device = extract_port_device(port_display)
        if not device:
            self._log("[SERIAL] Chưa chọn cổng COM.")
            return False
        try:
            ser = serial.Serial()
            ser.port = device
            ser.baudrate = int(baud)
            ser.timeout = 0.05
            ser.write_timeout = 0.2
            ser.dtr = False
            ser.rts = False
            ser.open()
        except Exception as exc:
            self._log(f"[SERIAL] Lỗi mở {device} @ {baud}: {exc}")
            return False

        with self._lock:
            self._ser = ser
            self._port = device
            self._baud = int(baud)
            self._stop_evt.clear()
            self._rx_thread = threading.Thread(target=self._rx_loop, name="Esp32SerialRx", daemon=True)
            self._rx_thread.start()
        self._log(f"[SERIAL] Đã kết nối {device} @ {baud} baud")
        self.send_control("PING")
        return True

    def disconnect(self) -> None:
        self._stop_evt.set()
        ser = None
        rx = None
        with self._lock:
            ser = self._ser
            self._ser = None
            rx = self._rx_thread
            self._rx_thread = None
        if rx and rx.is_alive() and rx is not threading.current_thread():
            rx.join(timeout=1.0)
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass
            self._log(f"[SERIAL] Đã ngắt kết nối {self._port}")

    def send_raw(self, line: str) -> bool:
        with self._lock:
            ser = self._ser
            if ser is None or not ser.is_open:
                return False
            try:
                ser.write(line.encode("ascii"))
                return True
            except Exception as exc:
                self._log(f"[SERIAL] Lỗi gửi (mất kết nối?): {exc}")
        self._handle_link_drop(f"Lỗi ghi serial: mất kết nối {self._port}")
        return False

    def send_control(self, cmd: str, arg1: str = "", arg2: str = "") -> bool:
        self._ctrl_seq += 1
        ts_us = int(time.perf_counter() * 1_000_000) & 0xFFFFFFFF
        pkt = encode_ctrl(self._ctrl_seq, ts_us, cmd, arg1, arg2)
        ok = self.send_raw(pkt)
        if ok:
            self._log(f"[TX] {pkt.strip()}")
        return ok

    def _handle_link_drop(self, reason: str) -> None:
        self.disconnect()
        if self._on_disconnect:
            self._on_disconnect(reason)

    def _log(self, text: str) -> None:
        if self._on_log:
            self._on_log(text)

    def _rx_loop(self) -> None:
        buf = bytearray()
        while not self._stop_evt.is_set():
            with self._lock:
                ser = self._ser
            if ser is None or not ser.is_open:
                break
            try:
                chunk = ser.read(ser.in_waiting or 1)
            except Exception as exc:
                if not self._stop_evt.is_set():
                    self._log(f"[SERIAL] Mất kết nối USB: {exc}")
                    self._handle_link_drop(str(exc))
                break
            if not chunk:
                continue
            buf.extend(chunk)
            while True:
                idx = buf.find(b"\n")
                if idx < 0:
                    break
                line = bytes(buf[:idx]).decode("utf-8", errors="replace").strip()
                del buf[:idx + 1]
                if not line:
                    continue
                parsed = parse_esp32_frame(line)
                if parsed is not None:
                    if self._on_message:
                        self._on_message(parsed)
                else:
                    self._log(f"[ESP32] {line}")
            if len(buf) > 4096:
                buf.clear()
