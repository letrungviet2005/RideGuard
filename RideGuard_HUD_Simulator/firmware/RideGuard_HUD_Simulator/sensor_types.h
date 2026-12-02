#pragma once
#include <stdint.h>
#include "rideguard_ai_v1_model.h"

// =============================================================================
// Shared sensor & HUD data structures for RideGuard_HUD_Simulator
// Reuses RadarTarget directly from rideguard_ai_v1_model.h (HLK-LD2417 layout).
// =============================================================================

static constexpr uint8_t SIM_MAX_TARGETS = 4;      // LD2417 supports up to 4 targets/frame
static constexpr uint8_t AI_MAX_TARGETS  = 3;      // Original firmware AI pipeline uses up to 3

struct SimRadarFrame {
  uint32_t    seq;
  uint32_t    timestampUs;      // Replay timestamp in microseconds (from CSV)
  uint32_t    rxMillis;         // ESP32 millis() when received
  uint8_t     count;
  RadarTarget targets[SIM_MAX_TARGETS];
};

struct SimImuSample {
  uint32_t seq;
  uint32_t timestampUs;         // Replay timestamp in microseconds (from CSV)
  uint32_t rxMillis;            // ESP32 millis() when received
  float    ax_g;
  float    ay_g;
  float    az_g;
  float    gx_dps;
  float    gy_dps;
  float    gz_dps;
  float    temp_c;
  bool     valid;
};

struct SimAiResult {
  bool     enabled;
  uint8_t  level;               // 0=NONE, 1=MONITOR, 2=HIGH
  float    probNone;
  float    probMonitor;
  float    probHigh;
  uint32_t inferTimeUs;
  float    chosenDistM;
  float    chosenSpeedKmh;
};

struct HudRenderedTarget {
  uint8_t id;
  bool    active;
  int16_t hudX;
  int16_t hudY;
  float   fwdM;
  float   latM;
  float   speedKmh;
  int16_t angleDeg;
};

struct HudRenderSnapshot {
  uint8_t           count;
  uint32_t          renderTimeUs;
  HudRenderedTarget targets[SIM_MAX_TARGETS];
};
