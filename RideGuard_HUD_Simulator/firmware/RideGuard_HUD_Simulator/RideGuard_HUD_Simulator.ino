/*
 * RideGuard_HUD_Simulator — ESP32 Realtime Sensor Replay & ST7789 HUD Firmware
 *
 * Uses the hardware-verified direct SPI.h ST7789 driver:
 *   SCK=GPIO18, MOSI=GPIO23, RST=GPIO2, DC=GPIO15, NO CS
 *   SPI_MODE3, 10 MHz, MSBFIRST, 240x240, RGB565, MADCTL=0x00
 *
 * Immediately renders the green double-chevron EGO icon on boot (without
 * waiting for Python, CSV, radar, IMU, or AI), then streams CSV replay data
 * over USB Serial @ 460800 baud into the frozen Random Forest v1 (48 trees,
 * 32 features) and Core 0 dirty-rectangle 30 FPS HUD renderer.
 */

#include <Arduino.h>
#include <SPI.h>
#include "sensor_types.h"
#include "st7789_direct.h"
#include "ai_engine.h"
#include "hud_renderer.h"
#include "sensor_replay.h"

// ---------- Hardware-Verified ST7789 Pinout & Serial Baud ----------
#define SIM_SERIAL_BAUD   460800
#define TFT_SCLK          18
#define TFT_MOSI          23
#define TFT_RST           2
#define TFT_DC            15

#define HUD_RENDER_MS     33      // ~30 FPS independent of radar scan rate
#define HUD_REPORT_MS     66      // ~15 Hz HUD + AI state report back to PC
#define HUD_TASK_STACK    12288   // Generous stack (matches esp32_tich_hop.ino)

static St7789Direct        g_tft(TFT_SCLK, TFT_MOSI, TFT_RST, TFT_DC);
static SensorReplayAdapter g_replay;
static RideGuardAiEngine   g_ai;
static HudRenderer         g_hud;

static portMUX_TYPE        g_hudMux = portMUX_INITIALIZER_UNLOCKED;
static volatile bool       g_forceHudClear = false;
static volatile bool       g_paused = false;
static volatile uint32_t   g_lastReplayTsUs = 0;
static volatile uint32_t   g_hudReportSeq = 0;
static HudRenderSnapshot   g_latestHudSnap{};
static volatile bool       g_hudSnapDirty = false;

// Single-slot bounded mailbox from Core 1 (Serial) -> Core 0 (HUD)
static SimRadarFrame       g_mailboxFrame{};
static volatile bool       g_mailboxReady = false;
static volatile bool       g_mountDirty = false;
static volatile float      g_pendingMountX = 0.0f;
static volatile float      g_pendingMountYaw = 0.0f;

static void hudRenderTask(void*) {
  uint32_t lastFrameMs = 0;
  for (;;) {
    SimRadarFrame incoming{};
    bool hasFrame = false;
    bool doClear = false;
    bool updateMount = false;
    float mountX = 0.0f, mountYaw = 0.0f;

    portENTER_CRITICAL(&g_hudMux);
    if (g_mailboxReady) {
      incoming = g_mailboxFrame;
      g_mailboxReady = false;
      hasFrame = true;
    }
    if (g_forceHudClear) {
      doClear = true;
      g_forceHudClear = false;
    }
    if (g_mountDirty) {
      mountX = g_pendingMountX;
      mountYaw = g_pendingMountYaw;
      g_mountDirty = false;
      updateMount = true;
    }
    portEXIT_CRITICAL(&g_hudMux);

    if (updateMount) g_hud.setMountCalibration(mountX, mountYaw);
    if (doClear) g_hud.reset();
    if (hasFrame) g_hud.ingestRadarFrame(incoming);

    uint32_t nowMs = millis();
    if (doClear || (!g_paused && (uint32_t)(nowMs - lastFrameMs) >= HUD_RENDER_MS)) {
      lastFrameMs = nowMs;
      HudRenderSnapshot snap = g_hud.render(g_tft, nowMs, doClear);
      portENTER_CRITICAL(&g_hudMux);
      g_latestHudSnap = snap;
      g_hudSnapDirty = true;
      portEXIT_CRITICAL(&g_hudMux);
    }
    vTaskDelay(pdMS_TO_TICKS(5));
  }
}

static void handleControl(const ReplayControlCmd& ctrl) {
  if (strcmp(ctrl.cmd, "PING") == 0) {
    SensorReplayAdapter::sendAck(Serial, ctrl.seq, ctrl.timestampUs, "PONG");
  } else if (strcmp(ctrl.cmd, "RESET") == 0 || strcmp(ctrl.cmd, "STOP") == 0) {
    g_paused = false;
    g_ai.reset();
    portENTER_CRITICAL(&g_hudMux);
    g_mailboxReady = false;
    g_forceHudClear = true;
    portEXIT_CRITICAL(&g_hudMux);
    SensorReplayAdapter::sendAck(Serial, ctrl.seq, ctrl.timestampUs, ctrl.cmd);
  } else if (strcmp(ctrl.cmd, "PAUSE") == 0) {
    g_paused = true;
    SensorReplayAdapter::sendAck(Serial, ctrl.seq, ctrl.timestampUs, "PAUSED");
  } else if (strcmp(ctrl.cmd, "RESUME") == 0) {
    g_paused = false;
    SensorReplayAdapter::sendAck(Serial, ctrl.seq, ctrl.timestampUs, "RESUMED");
  } else if (strcmp(ctrl.cmd, "MODE") == 0) {
    bool aiOn = (strcmp(ctrl.arg1, "AI") == 0);
    g_ai.setEnabled(aiOn);
    SensorReplayAdapter::sendAck(Serial, ctrl.seq, ctrl.timestampUs, aiOn ? "MODE_AI" : "MODE_RAW");
  } else if (strcmp(ctrl.cmd, "MOUNT") == 0) {
    float offX = strtof(ctrl.arg1, nullptr);
    float yawD = strtof(ctrl.arg2, nullptr);
    portENTER_CRITICAL(&g_hudMux);
    g_pendingMountX = offX;
    g_pendingMountYaw = yawD;
    g_mountDirty = true;
    portEXIT_CRITICAL(&g_hudMux);
    SensorReplayAdapter::sendAck(Serial, ctrl.seq, ctrl.timestampUs, "MOUNT_OK");
  } else {
    SensorReplayAdapter::sendErr(Serial, ctrl.seq, ctrl.timestampUs, "CMD");
  }
}

void setup() {
  Serial.setRxBufferSize(4096);
  Serial.begin(SIM_SERIAL_BAUD);
  delay(250);
  Serial.printf("# [BOOT 1/5] RideGuard_HUD_Simulator start | baud=%d | freeHeap=%lu B\n",
                SIM_SERIAL_BAUD, (unsigned long)ESP.getFreeHeap());

  // Stage 2: Initialize ST7789 using hardware-verified direct SPI.h (10 MHz, SPI_MODE3, MADCTL=0x00)
  Serial.println("# [BOOT 2/5] ST7789 direct SPI init (SCK=18 MOSI=23 RST=2 DC=15 10MHz MODE3 MADCTL=0x00)...");
  g_tft.begin();
  Serial.println("# [BOOT 3/5] ST7789 init OK -> drawing initial green EGO double-chevron...");

  // Stage 3: Draw green double-chevron EGO immediately on boot (no PC/CSV/radar required!)
  g_hud.drawInitialEgo(g_tft);
  Serial.printf("# [BOOT 4/5] Initial EGO drawn | AI RF v1 (%u trees, %u features) ready | freeHeap=%lu B\n",
                (unsigned)RG_AI_V1_NUM_TREES, (unsigned)RG_AI_V1_NUM_FEATURES,
                (unsigned long)ESP.getFreeHeap());

  g_ai.setEnabled(true);

  // Stage 5: Launch Core 0 HUD renderer (~30 FPS, decoupled from Serial & AI on Core 1)
  BaseType_t ok = xTaskCreatePinnedToCore(hudRenderTask, "hud_render", HUD_TASK_STACK, nullptr, 1, nullptr, 0);
  Serial.printf("# [BOOT 5/5] Core 0 hud_render task: %s | freeHeap=%lu B\n",
                ok == pdPASS ? "OK" : "FAIL", (unsigned long)ESP.getFreeHeap());

  SensorReplayAdapter::sendAck(Serial, 0, micros(), "READY_RIDEGUARD_HUD_SIM");
}

void loop() {
  static uint32_t lastReportMs = 0;

  // Non-blocking Serial intake (drain up to 12 packets per loop iteration)
  for (uint8_t step = 0; step < 12; ++step) {
    SimRadarFrame radar{};
    SimImuSample imu{};
    ReplayControlCmd ctrl{};
    ReplayMsgType type = g_replay.poll(Serial, Serial, radar, imu, ctrl);
    if (type == ReplayMsgType::NONE) break;

    if (type == ReplayMsgType::RADAR) {
      g_lastReplayTsUs = radar.timestampUs;
      g_ai.pushRadarFrame(radar.timestampUs, radar.count, radar.targets);
      portENTER_CRITICAL(&g_hudMux);
      g_mailboxFrame = radar;
      g_mailboxReady = true;
      portEXIT_CRITICAL(&g_hudMux);
      g_ai.evaluateIfDue(radar.timestampUs);
    } else if (type == ReplayMsgType::IMU) {
      g_lastReplayTsUs = imu.timestampUs;
      g_ai.pushImuSample(imu.timestampUs, imu.ax_g, imu.ay_g, imu.az_g,
                         imu.gx_dps, imu.gy_dps, imu.gz_dps);
      g_ai.evaluateIfDue(imu.timestampUs);
    } else if (type == ReplayMsgType::CTRL) {
      handleControl(ctrl);
    }
  }

  // Periodically send real ESP32 HUD & AI state back to desktop app (~15 Hz)
  uint32_t nowMs = millis();
  if ((uint32_t)(nowMs - lastReportMs) >= HUD_REPORT_MS) {
    HudRenderSnapshot snap{};
    bool dirty = false;
    portENTER_CRITICAL(&g_hudMux);
    if (g_hudSnapDirty) {
      snap = g_latestHudSnap;
      g_hudSnapDirty = false;
      dirty = true;
    }
    portEXIT_CRITICAL(&g_hudMux);

    if (dirty) {
      lastReportMs = nowMs;
      g_hudReportSeq++;
      SensorReplayAdapter::sendHudState(Serial, g_hudReportSeq, g_lastReplayTsUs, g_ai.lastResult(), snap);
    }
  }
}
