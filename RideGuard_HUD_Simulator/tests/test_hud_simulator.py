"""Comprehensive 20-case automated test suite (TC01-TC20) for RideGuard_HUD_Simulator."""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESKTOP_DIR = os.path.join(ROOT_DIR, "desktop")
if DESKTOP_DIR not in sys.path:
    sys.path.insert(0, DESKTOP_DIR)

from csv_loader import CsvFormatError, MissingTimestampError, load_csv_dataset
from protocol import (
    AckMessage,
    ErrMessage,
    HudStateMessage,
    ImuSample,
    RadarTarget,
    encode_ctrl,
    encode_imu,
    encode_radar,
    parse_esp32_frame,
    verify_and_strip_frame,
)
from replay_engine import HudPreviewTracker, RealtimeReplayEngine
from serial_manager import SerialManager


class RideGuardHudSimulatorTests(unittest.TestCase):
    # TC01: No rear vehicles
    def test_01_no_rear_vehicles(self):
        tracker = HudPreviewTracker()
        tracker.ingest_radar((), now_ms=0.0)
        self.assertEqual(tracker.snapshot(0.0), [])

    # TC02: Single vehicle directly behind center
    def test_02_single_vehicle_center_behind(self):
        tracker = HudPreviewTracker()
        tracker.ingest_radar((RadarTarget(11, 1, 10.0, 12.0, 0),), now_ms=0.0)
        snap = tracker.snapshot(0.0)
        self.assertEqual(len(snap), 1)
        self.assertEqual(snap[0].hud_x, HudPreviewTracker.EGO_X)
        self.assertGreater(snap[0].hud_y, HudPreviewTracker.EGO_Y)

    # TC03: Single vehicle approaching from left
    def test_03_single_vehicle_approaching_left(self):
        tracker = HudPreviewTracker()
        tracker.ingest_radar((RadarTarget(12, 1, 10.0, 18.0, -18),), now_ms=0.0)
        snap = tracker.snapshot(0.0)
        self.assertEqual(len(snap), 1)
        self.assertLess(snap[0].hud_x, HudPreviewTracker.EGO_X)
        self.assertLess(snap[0].lat_m, 0.0)

    # TC04: Single vehicle approaching from right
    def test_04_single_vehicle_approaching_right(self):
        tracker = HudPreviewTracker()
        tracker.ingest_radar((RadarTarget(13, 2, 10.0, 18.0, +18),), now_ms=0.0)
        snap = tracker.snapshot(0.0)
        self.assertEqual(len(snap), 1)
        self.assertGreater(snap[0].hud_x, HudPreviewTracker.EGO_X)
        self.assertGreater(snap[0].lat_m, 0.0)

    # TC05: Approaching vehicle moves UP toward EGO
    def test_05_vehicle_approaching_moves_up(self):
        tracker = HudPreviewTracker()
        ys = []
        for i, dist in enumerate([20.0, 16.0, 12.0, 8.0, 4.0]):
            t_ms = i * 65.0
            tracker.ingest_radar((RadarTarget(14, 1, dist, 25.0, -5),), now_ms=t_ms)
            ys.append(tracker.snapshot(t_ms)[0].hud_y)
        self.assertTrue(ys[-1] < ys[0], f"Expected hud_y to decrease (move up): {ys}")

    # TC06: Receding vehicle moves DOWN away from EGO
    def test_06_vehicle_receding_moves_down(self):
        tracker = HudPreviewTracker()
        ys = []
        for i, dist in enumerate([4.0, 8.0, 12.0, 16.0, 20.0]):
            t_ms = i * 65.0
            tracker.ingest_radar((RadarTarget(15, 2, dist, 0.0, 6),), now_ms=t_ms)
            ys.append(tracker.snapshot(t_ms)[0].hud_y)
        self.assertTrue(ys[-1] > ys[0], f"Expected hud_y to increase (move down): {ys}")

    # TC07: Overtaking vehicle leaving FoV clears cleanly
    def test_07_vehicle_overtaking_leaves_fov(self):
        path = os.path.join(ROOT_DIR, "datasets", "synthetic", "synthetic_overtake_and_dropout.csv")
        ds = load_csv_dataset(path)
        tracker = HudPreviewTracker()
        saw_target = False
        for ev in ds.events:
            t_ms = ev.timestamp_us / 1000.0
            tracker.ingest_radar(ev.radar_targets, now_ms=t_ms)
            if tracker.snapshot(t_ms):
                saw_target = True
        self.assertTrue(saw_target)
        # After empty frames exceed timeout (>650ms), target is cleanly removed
        last_ms = ds.events[-1].timestamp_us / 1000.0
        self.assertEqual(tracker.snapshot(last_ms), [])

    # TC08: Multiple simultaneous vehicles grouped into ONE frame & tracked independently
    def test_08_multiple_simultaneous_vehicles(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
            f.write("radar_id,ms,frame,id,huong,y_m,v_kmh,goc,lien_ket,ton_tai\n")
            f.write("LEFT,0,1,31,trai,12.0,15.0,-15,1,1\n")
            f.write("RIGHT,0,1,32,phai,10.0,10.0,15,1,1\n")
            f.write("LEFT,65,2,31,trai,11.7,15.0,-15,1,2\n")
            f.write("RIGHT,65,2,32,phai,9.8,10.0,15,1,2\n")
            tmp_path = f.name
        try:
            ds = load_csv_dataset(tmp_path)
            self.assertEqual(ds.radar_frame_count, 2)
            self.assertEqual(len(ds.events[0].radar_targets), 2)
            pkt = encode_radar(1, 0, list(ds.events[0].radar_targets))
            self.assertIn("$RADAR,1,0,2,31,", pkt)
            self.assertIn(",32,", pkt)

            tracker = HudPreviewTracker()
            tracker.ingest_radar(ds.events[0].radar_targets, now_ms=0.0)
            snap = {t.target_id: t for t in tracker.snapshot(0.0)}
            self.assertEqual(set(snap.keys()), {31, 32})
            self.assertLess(snap[31].hud_x, HudPreviewTracker.EGO_X)
            self.assertGreater(snap[32].hud_x, HudPreviewTracker.EGO_X)
        finally:
            os.remove(tmp_path)

    # TC09: Target dropout timeout + recycled Target ID jump handling
    def test_09_target_dropout_and_id_reuse(self):
        tracker = HudPreviewTracker()
        tracker.ingest_radar((RadarTarget(31, 1, 6.0, 20.0, -10),), now_ms=0.0)
        self.assertEqual(len(tracker.snapshot(100.0)), 1)
        # No infinite extrapolation; disappears cleanly after 650 ms
        self.assertEqual(tracker.snapshot(700.0), [])
        # Recycled ID 31 appears far away -> snaps immediately without ghost glide
        tracker.ingest_radar((RadarTarget(31, 2, 20.0, 5.0, +15),), now_ms=800.0)
        snap = tracker.snapshot(800.0)
        self.assertEqual(len(snap), 1)
        self.assertGreater(snap[0].fwd_m, 18.0)
        self.assertGreater(snap[0].hud_x, HudPreviewTracker.EGO_X)

    # TC10: Motorcycle direction change — independent IMU & Radar replay without dropping IMU
    def test_10_motorcycle_lane_change_imu_and_radar_independent(self):
        path = os.path.join(ROOT_DIR, "datasets", "synthetic", "synthetic_sync_multi_lane_change.csv")
        ds = load_csv_dataset(path)
        self.assertEqual(ds.imu_sample_count, 400)
        self.assertGreater(ds.radar_frame_count, 60)
        self.assertTrue(any(ev.kind == "IMU" and ev.imu_sample and abs(ev.imu_sample.gz_dps) > 10.0 for ev in ds.events))
        # EGO icon coordinate remains fixed regardless of IMU yaw
        self.assertEqual((HudPreviewTracker.EGO_X, HudPreviewTracker.EGO_Y), (120, 44))

    # TC11: Pause and Resume preserve timeline accurately
    def test_11_pause_and_resume(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
            f.write("ms,frame,id,huong,y_m,v_kmh,goc\n")
            for i in range(6):
                f.write(f"{i * 50},{i + 1},10,trai,{15 - i:.1f},10.0,-5\n")
            tmp_path = f.name
        try:
            ds = load_csv_dataset(tmp_path)
            sent = []
            done = threading.Event()
            engine = RealtimeReplayEngine(send_packet=sent.append, on_finish=done.set)
            engine.load(ds)
            engine.start()
            time.sleep(0.08)
            engine.pause()
            count_at_pause = len(sent)
            self.assertEqual(engine.metrics().state, "PAUSED")
            time.sleep(0.12)
            # Must NOT advance while paused
            self.assertEqual(len(sent), count_at_pause)
            engine.resume()
            self.assertTrue(done.wait(timeout=2.0))
            self.assertEqual(len(sent), 6)
        finally:
            os.remove(tmp_path)

    # TC12: Restart dataset resets index, sequence, and tracker
    def test_12_restart_dataset(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
            f.write("ms,frame,id,huong,y_m,v_kmh,goc\n")
            for i in range(4):
                f.write(f"{i * 20},{i + 1},10,trai,{12 - i:.1f},10.0,0\n")
            tmp_path = f.name
        try:
            ds = load_csv_dataset(tmp_path)
            sent = []
            done = threading.Event()
            engine = RealtimeReplayEngine(send_packet=sent.append, on_finish=done.set)
            engine.load(ds)
            engine.start()
            self.assertTrue(done.wait(timeout=1.5))
            self.assertEqual(len(sent), 4)

            done.clear()
            sent.clear()
            engine.restart()
            self.assertTrue(done.wait(timeout=1.5))
            self.assertEqual(len(sent), 4)
            self.assertTrue(sent[0].startswith("$RADAR,1,0,"))
        finally:
            os.remove(tmp_path)

    # TC13: Malformed CSV rejected cleanly
    def test_13_malformed_csv(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
            f.write("foo,bar,baz\n1,2,3\n")
            tmp_path = f.name
        try:
            with self.assertRaises(CsvFormatError):
                load_csv_dataset(tmp_path)
        finally:
            os.remove(tmp_path)

    # TC14: Invalid timestamps rejected & missing timestamp requires assumed_hz
    def test_14_invalid_and_missing_timestamps(self):
        # Backwards timestamp
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
            f.write("ms,frame,id,huong,y_m,v_kmh,goc\n100,1,1,trai,10.0,5.0,0\n50,2,1,trai,9.5,5.0,0\n")
            bad_ts = f.name
        # Missing timestamp
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
            f.write("frame,id,huong,y_m,v_kmh,goc\n1,1,trai,10.0,5.0,0\n2,1,trai,9.5,5.0,0\n")
            no_ts = f.name
        try:
            with self.assertRaises(CsvFormatError):
                load_csv_dataset(bad_ts)
            with self.assertRaises(MissingTimestampError):
                load_csv_dataset(no_ts)
            ds = load_csv_dataset(no_ts, assumed_hz=20.0)
            self.assertTrue(ds.assumed_timing)
            self.assertEqual(ds.assumed_hz, 20.0)
            self.assertEqual(ds.events[1].timestamp_us, 50_000)
        finally:
            os.remove(bad_ts)
            os.remove(no_ts)

    # TC15: USB Serial disconnect handled gracefully without crash
    def test_15_usb_serial_disconnect_handling(self):
        disconnects = []
        logs = []
        mgr = SerialManager(on_log=logs.append, on_disconnect=disconnects.append)

        class BrokenSerial:
            is_open = True
            in_waiting = 0

            def write(self, _data):
                raise OSError("USB device unplugged")

            def close(self):
                self.is_open = False

        mgr._ser = BrokenSerial()
        mgr._port = "COM99"
        ok = mgr.send_raw("$CTRL,1,0,PING*00\n")
        self.assertFalse(ok)
        self.assertFalse(mgr.connected)
        self.assertEqual(len(disconnects), 1)

    # TC16: Corrupted / truncated / bad-CRC packets rejected
    def test_16_corrupted_packets_rejected(self):
        valid_ack = "$ACK,1,1000,PONG*1A"
        # Compute exact valid frame first
        from protocol import frame_body
        good = frame_body("ACK,1,1000,PONG")
        parsed = parse_esp32_frame(good)
        self.assertIsInstance(parsed, AckMessage)
        self.assertEqual(parsed.status, "PONG")

        # Flip one character -> CRC must fail
        corrupted = good[:-4] + "X" + good[-3:]
        self.assertIsNone(parse_esp32_frame(corrupted))
        self.assertIsNone(parse_esp32_frame("$RADAR,1,0,1"))  # truncated
        self.assertIsNone(verify_and_strip_frame("GARBAGE"))
        self.assertIsInstance(parse_esp32_frame(frame_body("ERR,2,500,CRC")), ErrMessage)

    # TC17: AI mode protocol & ground-truth isolation
    def test_17_ai_mode_and_ground_truth_isolation(self):
        from protocol import frame_body
        self.assertIn("CTRL,1,0,MODE,AI", encode_ctrl(1, 0, "MODE", "AI"))
        self.assertIn("CTRL,2,0,MODE,RAW", encode_ctrl(2, 0, "MODE", "RAW"))

        hud_line = frame_body("HUD,5,200000,1,2,0.05,0.15,0.80,1450,2200,1,31,88,125,8.50,-2.10,18.5,-14")
        msg = parse_esp32_frame(hud_line)
        self.assertIsInstance(msg, HudStateMessage)
        assert isinstance(msg, HudStateMessage)
        self.assertTrue(msg.ai_enabled)
        self.assertEqual(msg.ai_level, 2)
        self.assertEqual(msg.infer_us, 1450)
        self.assertEqual(len(msg.targets), 1)
        self.assertEqual(msg.targets[0].hud_x, 88)

        # Ensure ground-truth label from CSV is NEVER emitted in RADAR or IMU packets
        ds = load_csv_dataset(os.path.join(ROOT_DIR, "datasets", "synthetic", "synthetic_center_approach.csv"))
        self.assertTrue(ds.has_ground_truth)
        pkt = encode_radar(1, 0, list(ds.events[0].radar_targets))
        self.assertNotIn("MONITOR", pkt)
        self.assertNotIn("HIGH", pkt)

    # TC18: Realtime timestamp pacing & speed scaling (2x vs 1x)
    def test_18_realtime_pacing_and_speed_scaling(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
            f.write("ms,frame,id,huong,y_m,v_kmh,goc\n0,1,1,trai,12.0,5.0,0\n100,2,1,trai,11.5,5.0,0\n200,3,1,trai,11.0,5.0,0\n")
            tmp_path = f.name
        try:
            ds = load_csv_dataset(tmp_path)
            done = threading.Event()
            sent = []
            engine = RealtimeReplayEngine(send_packet=sent.append, on_finish=done.set)
            engine.load(ds)
            engine.set_speed(2.0)  # 200ms dataset @ 2x -> ~100ms wall time
            t0 = time.perf_counter()
            engine.start()
            self.assertTrue(done.wait(timeout=1.5))
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.assertEqual(len(sent), 3)
            self.assertGreaterEqual(elapsed_ms, 80.0)
            self.assertLess(elapsed_ms, 260.0)
        finally:
            os.remove(tmp_path)

    # TC19: Continuous replay stability over full 400-sample synchronized dataset
    def test_19_continuous_replay_stability(self):
        ds = load_csv_dataset(os.path.join(ROOT_DIR, "datasets", "synthetic", "synthetic_sync_multi_lane_change.csv"))
        sent = []
        done = threading.Event()
        engine = RealtimeReplayEngine(send_packet=sent.append, on_finish=done.set)
        engine.load(ds)
        engine.set_speed(20.0)  # fast deterministic stress run (4s -> ~0.2s)
        engine.start()
        self.assertTrue(done.wait(timeout=3.0))
        self.assertEqual(len(sent), len(ds.events))
        # Verify real recorded excerpt CSV from RideGuard also loads cleanly
        real_excerpt = os.path.join(ROOT_DIR, "datasets", "real_radar_recorded_excerpt.csv")
        if os.path.isfile(real_excerpt):
            real_ds = load_csv_dataset(real_excerpt)
            self.assertEqual(real_ds.radar_frame_count, 7)

    # TC20: Flicker-free dirty-rectangle invariant on ST7789 renderer
    def test_20_flicker_free_dirty_rect_invariant(self):
        hud_h = os.path.join(ROOT_DIR, "firmware", "RideGuard_HUD_Simulator", "hud_renderer.h")
        with open(hud_h, "r", encoding="utf-8") as f:
            src = f.read()
        # Inside render(), fillScreen must ONLY appear guarded by `if (forceClear)` — never unconditionally per frame!
        render_idx = src.index("HudRenderSnapshot render(")
        render_src = src[render_idx:]
        self.assertEqual(render_src.count("tft.fillScreen("), 1)
        self.assertIn("if (forceClear) {\n      tft.fillScreen(COLOR_BLACK);", render_src)
        self.assertIn("eraseChevronBox(tft, oldS.x, oldS.y);", render_src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
