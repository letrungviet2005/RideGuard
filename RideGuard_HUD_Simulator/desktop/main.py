#!/usr/bin/env python3
"""RideGuard_HUD_Simulator — Desktop Realtime CSV Replay & ESP32 ST7789 HUD Tester.

Launch with:
    python main.py
"""
from __future__ import annotations

import os
import queue
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import List, Optional

# Ensure sibling modules resolve cleanly regardless of working directory
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from csv_loader import (
    CsvFormatError,
    MissingTimestampError,
    ReplayDataset,
    ReplayEvent,
    load_csv_dataset,
)
from protocol import (
    AI_LEVEL_NAMES,
    AckMessage,
    ErrMessage,
    EspHudTarget,
    HudStateMessage,
    ParsedEspMessage,
)
from replay_engine import HudPreviewTracker, RealtimeReplayEngine
from serial_manager import SerialManager, list_com_ports
from warning_preview import WarningPreview,open_debug

HUD_CANVAS_PX = 300
HUD_SCALE = HUD_CANVAS_PX / 240.0

MOUNT_PRESETS = {
    "Giữa xe (0.00 m)": (0.0, 0.0),
    "Gương Trái (-0.25 m)": (-0.25, 0.0),
    "Gương Phải (+0.25 m)": (0.25, 0.0),
}


class RideGuardHudSimulatorApp:
    def __init__(self, root: tk.Tk):
        self.warning_preview=WarningPreview()
        self.root = root
        self.root.title("RideGuard_HUD_Simulator — Realtime CSV Replay & ESP32 ST7789 HUD")
        self.root.geometry("1260x780")
        self.root.minsize(1100, 700)

        self._ui_queue: "queue.Queue[tuple]" = queue.Queue()
        self._dataset: Optional[ReplayDataset] = None
        self._esp_hud_state: Optional[HudStateMessage] = None
        self._pc_preview_targets: List[EspHudTarget] = []
        self._ai_mode = tk.StringVar(value="AI")
        self._speed_var = tk.StringVar(value="1x")
        self._baud_var = tk.StringVar(value="460800")
        self._port_var = tk.StringVar(value="")
        self._mount_var = tk.StringVar(value="Giữa xe (0.00 m)")

        self.serial_mgr = SerialManager(
            on_message=lambda m: self._ui_queue.put(("esp_msg", m)),
            on_log=lambda s: self._ui_queue.put(("log", s)),
            on_disconnect=lambda r: self._ui_queue.put(("disconnect", r)),
        )
        self.replay = RealtimeReplayEngine(
            send_packet=self._send_replay_packet,
            on_event=self._on_replay_event,
            on_finish=lambda: self._ui_queue.put(("finished", None)),
        )

        self._build_ui()
        self._refresh_ports()
        self._draw_hud_canvas([], is_esp32_live=False)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(40, self._poll_ui)

    def _build_ui(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        main = ttk.Frame(self.root, padding=10)
        main.pack(fill=tk.BOTH, expand=True)
        main.columnconfigure(0, weight=0, minsize=350)
        main.columnconfigure(1, weight=0, minsize=340)
        main.columnconfigure(2, weight=1)
        main.rowconfigure(0, weight=1)

        # ===================== LEFT COLUMN: CSV + COM + PLAYBACK =====================
        left = ttk.Frame(main)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        # --- Dataset frame ---
        ds_frame = ttk.LabelFrame(left, text="1. Dataset CSV", padding=8)
        ds_frame.pack(fill=tk.X, pady=(0, 8))
        ttk.Button(ds_frame, text="Chọn file CSV...", command=self._choose_csv).pack(fill=tk.X)
        self.lbl_file = ttk.Label(ds_frame, text="File: (chưa chọn)", wraplength=320)
        self.lbl_file.pack(anchor="w", pady=(4, 0))
        self.lbl_adapter = ttk.Label(ds_frame, text="Adapter: —", wraplength=320)
        self.lbl_adapter.pack(anchor="w")
        self.lbl_counts = ttk.Label(ds_frame, text="Mẫu: 0 Radar | 0 IMU | Thời lượng: 0.00 s")
        self.lbl_counts.pack(anchor="w")
        self.lbl_cols = ttk.Label(ds_frame, text="Cột: —", wraplength=320, foreground="#444")
        self.lbl_cols.pack(anchor="w", pady=(2, 0))

        # --- ESP32 Serial frame ---
        com_frame = ttk.LabelFrame(left, text="2. Kết nối ESP32 (USB Serial)", padding=8)
        com_frame.pack(fill=tk.X, pady=(0, 8))
        row_port = ttk.Frame(com_frame)
        row_port.pack(fill=tk.X)
        self.cmb_port = ttk.Combobox(row_port, textvariable=self._port_var, state="readonly", width=22)
        self.cmb_port.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(row_port, text="Làm mới", width=9, command=self._refresh_ports).pack(side=tk.LEFT, padx=(4, 0))

        row_baud = ttk.Frame(com_frame)
        row_baud.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(row_baud, text="Baud:").pack(side=tk.LEFT)
        ttk.Combobox(
            row_baud, textvariable=self._baud_var, values=("115200", "460800", "921600"), width=10
        ).pack(side=tk.LEFT, padx=(4, 8))
        self.btn_connect = ttk.Button(row_baud, text="Connect ESP32", command=self._connect_esp32)
        self.btn_connect.pack(side=tk.LEFT, padx=(0, 4))
        self.btn_disconnect = ttk.Button(row_baud, text="Disconnect", command=self._disconnect_esp32, state=tk.DISABLED)
        self.btn_disconnect.pack(side=tk.LEFT)
        self.lbl_conn = ttk.Label(com_frame, text="Trạng thái: Chưa kết nối ESP32 (Chế độ PC Preview)")
        self.lbl_conn.pack(anchor="w", pady=(4, 0))

        # --- Mode & Mount calibration ---
        cfg_frame = ttk.LabelFrame(left, text="3. Chế độ AI & Vị trí lắp Radar", padding=8)
        cfg_frame.pack(fill=tk.X, pady=(0, 8))
        row_mode = ttk.Frame(cfg_frame)
        row_mode.pack(fill=tk.X)
        ttk.Radiobutton(row_mode, text="AI Mode (RF 48 cây)", value="AI", variable=self._ai_mode, command=self._apply_mode).pack(side=tk.LEFT)
        ttk.Radiobutton(row_mode, text="Raw Tracking Mode", value="RAW", variable=self._ai_mode, command=self._apply_mode).pack(side=tk.LEFT, padx=(10, 0))

        row_mount = ttk.Frame(cfg_frame)
        row_mount.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(row_mount, text="Vị trí gắn:").pack(side=tk.LEFT)
        cmb_mount = ttk.Combobox(row_mount, textvariable=self._mount_var, values=tuple(MOUNT_PRESETS.keys()), state="readonly", width=22)
        cmb_mount.pack(side=tk.LEFT, padx=(6, 0), fill=tk.X, expand=True)
        cmb_mount.bind("<<ComboboxSelected>>", lambda _e: self._apply_mount())

        # --- Playback controls ---
        pb_frame = ttk.LabelFrame(left, text="4. Điều khiển phát lại thời gian thực", padding=8)
        pb_frame.pack(fill=tk.X, pady=(0, 8))
        r1 = ttk.Frame(pb_frame)
        r1.pack(fill=tk.X)
        ttk.Button(r1, text="Start Replay", command=self._start_replay).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        ttk.Button(r1, text="Pause", command=self._pause_replay).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        ttk.Button(r1, text="Resume", command=self._resume_replay).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))

        r2 = ttk.Frame(pb_frame)
        r2.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(r2, text="Stop", command=self._stop_replay).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        ttk.Button(r2, text="Restart", command=self._restart_replay).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))

        r3 = ttk.Frame(pb_frame)
        r3.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(r3, text="Tốc độ:").pack(side=tk.LEFT)
        for sp in ("0.5x", "1x", "2x"):
            ttk.Radiobutton(r3, text=sp, value=sp, variable=self._speed_var, command=self._apply_speed).pack(side=tk.LEFT, padx=6)

        self.progress = ttk.Progressbar(pb_frame, mode="determinate", maximum=100.0)
        self.progress.pack(fill=tk.X, pady=(8, 2))
        self.lbl_time = ttk.Label(pb_frame, text="Thời gian: 00:00.00 / 00:00.00 | Trạng thái: IDLE")
        self.lbl_time.pack(anchor="w")

        # --- Stream status ---
        st_frame = ttk.LabelFrame(left, text="5. Trạng thái cảm biến & theo dõi", padding=8)
        st_frame.pack(fill=tk.BOTH, expand=True)
        self.lbl_radar_st = ttk.Label(st_frame, text="Radar: 0 frames gửi | Phương tiện theo dõi: 0")
        self.lbl_radar_st.pack(anchor="w")
        self.lbl_imu_st = ttk.Label(st_frame, text="IMU: Chưa có dữ liệu", wraplength=320)
        self.lbl_imu_st.pack(anchor="w", pady=(2, 0))
        self.lbl_ai_st = ttk.Label(st_frame, text="AI ESP32: Chưa nhận kết quả", wraplength=320)
        self.lbl_ai_st.pack(anchor="w", pady=(2, 0))

        # ===================== CENTER COLUMN: ST7789 HUD PREVIEW =====================
        center = ttk.LabelFrame(main, text="HUD Preview (240×240 ST7789)", padding=8)
        center.grid(row=0, column=1, sticky="nsew", padx=(0, 8))

        self.lbl_hud_source = ttk.Label(
            center,
            text="GIÁ TRỊ DỰ KIẾN (PC Preview — chưa kết nối ESP32)",
            foreground="#b45309",
            wraplength=310,
            justify=tk.CENTER,
        )
        self.lbl_hud_source.pack(pady=(0, 6))

        self.hud_canvas = tk.Canvas(
            center,
            width=HUD_CANVAS_PX,
            height=HUD_CANVAS_PX,
            bg="#000000",
            highlightthickness=1,
            highlightbackground="#333333",
        )
        self.hud_canvas.pack()

        ttk.Label(
            center,
            text="EGO (xanh lá) cố định phía trên.\nTarget (đỏ) di chuyển theo tọa độ tương đối Radar.\nKhông vẽ chữ/làn lên ST7789 ở chế độ mặc định.",
            justify=tk.CENTER,
            foreground="#555",
        ).pack(pady=(8, 0))

        # ===================== RIGHT COLUMN: TARGET DEBUG TABLE + SERIAL LOG =====================
        right = ttk.Frame(main)
        right.grid(row=0, column=2, sticky="nsew")
        right.rowconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)

        tbl_frame = ttk.LabelFrame(right, text="Bảng Debug Phương Tiện Radar (chỉ hiển thị trên PC)", padding=6)
        tbl_frame.grid(row=0, column=0, sticky="nsew", pady=(0, 8))
        ttk.Button(tbl_frame,text="Debug cảnh báo V2 (PC)",command=lambda:open_debug(self)).pack()
        cols = ("id", "dist", "ang", "vel", "lat", "hx", "hy", "ai")
        self.tree = ttk.Treeview(tbl_frame, columns=cols, show="headings", height=8)
        headers = [
            ("id", "ID", 44),
            ("dist", "Dist(m)", 64),
            ("ang", "Angle(°)", 64),
            ("vel", "Vel(km/h)", 76),
            ("lat", "Lat(m)", 64),
            ("hx", "HUD X", 56),
            ("hy", "HUD Y", 56),
            ("ai", "AI Pred", 110),
        ]
        for cid, text, width in headers:
            self.tree.heading(cid, text=text)
            self.tree.column(cid, width=width, anchor=tk.CENTER)
        self.tree.pack(fill=tk.BOTH, expand=True)

        log_frame = ttk.LabelFrame(right, text="Serial Log", padding=6)
        log_frame.grid(row=1, column=0, sticky="nsew")
        self.log_text = tk.Text(log_frame, height=12, bg="#111111", fg="#d4d4d4", font=("Consolas", 9), state=tk.DISABLED)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.configure(yscrollcommand=sb.set)

    # ===================== ACTIONS =====================

    def _log(self, line: str) -> None:
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, line + "\n")
        # Keep log bounded to last 500 lines
        line_count = int(self.log_text.index("end-1c").split(".")[0])
        if line_count > 500:
            self.log_text.delete("1.0", f"{line_count - 500}.0")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _refresh_ports(self) -> None:
        ports = list_com_ports()
        self.cmb_port["values"] = ports
        if ports and not self._port_var.get():
            self._port_var.set(ports[0])
        elif not ports:
            self._port_var.set("")

    def _choose_csv(self) -> None:
        initial_dir = os.path.join(os.path.dirname(SCRIPT_DIR), "datasets")
        if not os.path.isdir(initial_dir):
            initial_dir = os.path.dirname(SCRIPT_DIR)
        path = filedialog.askopenfilename(
            title="Chọn file CSV dữ liệu cảm biến",
            initialdir=initial_dir,
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            ds = load_csv_dataset(path)
        except MissingTimestampError:
            hz = simpledialog.askfloat(
                "Thiếu cột Timestamp",
                "File CSV không có cột timestamp.\nNhập tần số lấy mẫu giả định (Hz) để phát lại:",
                initialvalue=15.4,
                minvalue=0.5,
                maxvalue=500.0,
                parent=self.root,
            )
            if hz is None:
                return
            try:
                ds = load_csv_dataset(path, assumed_hz=hz)
            except CsvFormatError as exc:
                messagebox.showerror("Lỗi CSV", str(exc))
                return
        except CsvFormatError as exc:
            messagebox.showerror("Lỗi định dạng CSV", str(exc))
            return

        self._dataset = ds
        self._esp_hud_state = None
        self._pc_preview_targets = []
        self.replay.load(ds)

        self.lbl_file.configure(text=f"File: {ds.filename}")
        timing_note = f" [GIẢ ĐỊNH {ds.assumed_hz:.1f} Hz]" if ds.assumed_timing else " [Timestamp thật]"
        self.lbl_adapter.configure(text=f"Adapter: {ds.adapter_name}{timing_note}")
        self.lbl_counts.configure(
            text=f"Mẫu: {ds.radar_frame_count} Radar | {ds.imu_sample_count} IMU | Thời lượng: {ds.duration_s:.2f} s"
        )
        cols_preview = ", ".join(ds.columns[:12]) + ("…" if len(ds.columns) > 12 else "")
        self.lbl_cols.configure(text=f"Cột ({len(ds.columns)}): {cols_preview}")
        self._log(f"[CSV] Nạp '{ds.filename}' ({ds.adapter_name}): {len(ds.events)} sự kiện, {ds.duration_s:.2f}s")
        for w in ds.warnings:
            self._log(f"[WARN] {w}")
        self._draw_hud_canvas([], is_esp32_live=self.serial_mgr.connected)

    def _connect_esp32(self) -> None:
        port = self._port_var.get()
        try:
            baud = int(self._baud_var.get())
        except ValueError:
            messagebox.showerror("Baud lỗi", "Baud rate phải là số nguyên (ví dụ 460800).")
            return
        if self.serial_mgr.connect(port, baud):
            self.btn_connect.configure(state=tk.DISABLED)
            self.btn_disconnect.configure(state=tk.NORMAL)
            self.lbl_conn.configure(text=f"Trạng thái: Đã kết nối {port.split(' — ')[0]} @ {baud}")
            self._apply_mode()
            self._apply_mount()

    def _disconnect_esp32(self) -> None:
        self.serial_mgr.disconnect()
        self._esp_hud_state = None
        self.btn_connect.configure(state=tk.NORMAL)
        self.btn_disconnect.configure(state=tk.DISABLED)
        self.lbl_conn.configure(text="Trạng thái: Chưa kết nối ESP32 (Chế độ PC Preview)")

    def _apply_mode(self) -> None:
        mode = self._ai_mode.get()
        if self.serial_mgr.connected:
            self.serial_mgr.send_control("MODE", mode)
        self._log(f"[MODE] Chuyển sang {mode}")

    def _apply_mount(self) -> None:
        off_x, yaw = MOUNT_PRESETS.get(self._mount_var.get(), (0.0, 0.0))
        self.replay.preview_tracker.set_mount(off_x, yaw)
        if self.serial_mgr.connected:
            self.serial_mgr.send_control("MOUNT", f"{off_x:.2f}", f"{yaw:.1f}")

    def _apply_speed(self) -> None:
        speed = float(self._speed_var.get().rstrip("x"))
        self.replay.set_speed(speed)
        self._log(f"[SPEED] Tốc độ phát lại: {speed}x")

    def _start_replay(self) -> None:
        if self._dataset is None:
            messagebox.showinfo("Chưa có CSV", "Hãy chọn một file CSV trước khi bắt đầu phát lại.")
            return
        if self.serial_mgr.connected:
            self.serial_mgr.send_control("RESET")
            self._apply_mode()
            self._apply_mount()
        self.replay.start()
        self._log("[REPLAY] Bắt đầu phát lại theo thời gian thực.")

    def _pause_replay(self) -> None:
        self.replay.pause()
        if self.serial_mgr.connected:
            self.serial_mgr.send_control("PAUSE")
        self._log("[REPLAY] Tạm dừng.")

    def _resume_replay(self) -> None:
        self.replay.resume()
        if self.serial_mgr.connected:
            self.serial_mgr.send_control("RESUME")
        self._log("[REPLAY] Tiếp tục phát.")

    def _stop_replay(self) -> None:
        self.replay.stop()
        self._pc_preview_targets = []
        if self.serial_mgr.connected:
            self.serial_mgr.send_control("STOP")
        self._log("[REPLAY] Đã dừng.")

    def _restart_replay(self) -> None:
        if self._dataset is None:
            return
        if self.serial_mgr.connected:
            self.serial_mgr.send_control("RESET")
        self.replay.restart()
        self._log("[REPLAY] Khởi động lại từ đầu dataset.")

    def _send_replay_packet(self, pkt: str) -> None:
        if self.serial_mgr.connected:
            self.serial_mgr.send_raw(pkt)

    def _on_replay_event(self, ev: ReplayEvent, preview_targets: List[EspHudTarget]) -> None:
        self._ui_queue.put(("replay_ev", (ev, preview_targets)))

    # ===================== UI RENDERING & POLLING =====================

    def _draw_oblique_chevron_layer(
        self, cx_240: int, cy_240: int,
        tip_dy: int, notch_dy: int,
        outer_dx: int, outer_dy: int,
        inner_dx: int, inner_dy: int,
        color: str,
    ) -> None:
        s = HUD_SCALE
        cx = cx_240 * s
        cy = cy_240 * s
        pts = [
            cx, cy + tip_dy * s,
            cx - outer_dx * s, cy + outer_dy * s,
            cx - inner_dx * s, cy + inner_dy * s,
            cx, cy + notch_dy * s,
            cx + inner_dx * s, cy + inner_dy * s,
            cx + outer_dx * s, cy + outer_dy * s,
        ]
        self.hud_canvas.create_polygon(*pts, fill=color, outline="")

    def _draw_oblique_double_chevron(
        self, cx_240: int, cy_240: int, main_color: str, depth_color: str
    ) -> None:
        # Exact same slightly oblique top-down perspective geometry as ESP32 hud_renderer.h:
        # Front chevron (narrower, foreshortened) + Rear chevron (wider flared tail, bolder)
        self._draw_oblique_chevron_layer(cx_240, cy_240 + 2, -13, -8, 13, -1, 9, 1, depth_color)
        self._draw_oblique_chevron_layer(cx_240, cy_240,     -13, -8, 13, -1, 9, 1, main_color)
        self._draw_oblique_chevron_layer(cx_240, cy_240 + 2,  -3,  3, 18, 11, 12, 13, depth_color)
        self._draw_oblique_chevron_layer(cx_240, cy_240,      -3,  3, 18, 11, 12, 13, main_color)

    def draw_ego_arrow_oblique(self, cx_240: int, cy_240: int) -> None:
        """Render green EGO motorcycle icon in slightly oblique top-down perspective."""
        self._draw_oblique_double_chevron(cx_240, cy_240, "#00FF00", "#007400")

    def draw_target_arrow_oblique(self, cx_240: int, cy_240: int) -> None:
        """Render red rear-vehicle icon in slightly oblique top-down perspective."""
        self._draw_oblique_double_chevron(cx_240, cy_240, "#FF0000", "#840000")

    def _draw_hud_canvas(self, targets: List[EspHudTarget], is_esp32_live: bool) -> None:
        self.hud_canvas.delete("all")
        if is_esp32_live:
            self.lbl_hud_source.configure(
                text="TRẠNG THÁI THỰC TẾ TỪ ESP32 ($HUD feedback)",
                foreground="#15803d",
            )
        else:
            self.lbl_hud_source.configure(
                text="GIÁ TRỊ DỰ KIẾN (PC Preview — chưa kết nối ESP32)",
                foreground="#b45309",
            )
        # Fixed green EGO oblique double chevron near top-center (always upright)
        self.draw_ego_arrow_oblique(HudPreviewTracker.EGO_X, HudPreviewTracker.EGO_Y)
        # Relative red TARGET oblique double chevrons
        for t in targets:
            self.draw_target_arrow_oblique(t.hud_x, t.hud_y)

    def _update_target_table(self, targets: List[EspHudTarget], ai_label: str) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        for t in targets:
            self.tree.insert(
                "",
                tk.END,
                values=(
                    t.target_id,
                    f"{t.fwd_m:.2f}",
                    f"{t.angle_deg:+d}",
                    f"{t.v_kmh:.1f}",
                    f"{t.lat_m:+.2f}",
                    t.hud_x,
                    t.hud_y,
                    ai_label,
                ),
            )

    def _poll_ui(self) -> None:
        dirty_hud = False
        while True:
            try:
                kind, payload = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                self._log(payload)
            elif kind == "disconnect":
                self._disconnect_esp32()
                self._log(f"[SERIAL] {payload}")
            elif kind == "finished":
                self._log("[REPLAY] Đã phát xong toàn bộ dataset.")
            elif kind == "replay_ev":
                _ev, preview_targets = payload
                self.warning_preview.feed(_ev)
                self._pc_preview_targets = preview_targets
                dirty_hud = True
            elif kind == "esp_msg":
                msg: ParsedEspMessage = payload
                if isinstance(msg, AckMessage):
                    self._log(f"[ESP32 ACK] seq={msg.seq} status={msg.status}")
                elif isinstance(msg, ErrMessage):
                    self._log(f"[ESP32 ERR] seq={msg.seq} reason={msg.reason}")
                elif isinstance(msg, HudStateMessage):
                    self._esp_hud_state = msg
                    dirty_hud = True

        m = self.replay.metrics()
        pct = (m.elapsed_us / m.duration_us * 100.0) if m.duration_us > 0 else 0.0
        self.progress["value"] = pct

        def fmt_t(us: int) -> str:
            s = us / 1_000_000.0
            mins = int(s // 60)
            return f"{mins:02d}:{s - mins * 60:05.2f}"

        self.lbl_time.configure(
            text=f"Thời gian: {fmt_t(m.elapsed_us)} / {fmt_t(m.duration_us)} | {m.state} ({m.speed}x)"
        )

        is_live = self.serial_mgr.connected and self._esp_hud_state is not None
        active_targets = self._esp_hud_state.targets if is_live else self._pc_preview_targets

        if is_live and self._esp_hud_state is not None:
            es = self._esp_hud_state
            ai_txt = AI_LEVEL_NAMES.get(es.ai_level, str(es.ai_level)) if es.ai_enabled else "RAW MODE (AI OFF)"
            gt_note = f" | CSV GT: {m.last_gt_label}" if m.last_gt_label is not None else ""
            self.lbl_ai_st.configure(
                text=f"AI ESP32: {ai_txt} (P={es.prob_none:.2f}/{es.prob_monitor:.2f}/{es.prob_high:.2f}, {es.infer_us}µs){gt_note}"
            )
            ai_col = ai_txt
        else:
            gt_note = f" (CSV GT: {m.last_gt_label})" if m.last_gt_label is not None else ""
            self.lbl_ai_st.configure(text=f"AI ESP32: Chưa kết nối ESP32{gt_note}")
            ai_col = "Chưa nối ESP32"

        self.lbl_radar_st.configure(
            text=f"Radar: {m.radar_sent} frames gửi | Xe theo dõi: {len(active_targets)} | Jitter max: {m.max_jitter_ms:.1f} ms"
        )
        self.lbl_imu_st.configure(text=f"IMU ({m.imu_sent} mẫu): {m.last_imu_summary}")

        if dirty_hud:
            self._draw_hud_canvas(active_targets, is_esp32_live=is_live)
            self._update_target_table(active_targets, ai_col)

        self.root.after(40, self._poll_ui)

    def _on_close(self) -> None:
        self.replay.stop()
        self.serial_mgr.disconnect()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    RideGuardHudSimulatorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
