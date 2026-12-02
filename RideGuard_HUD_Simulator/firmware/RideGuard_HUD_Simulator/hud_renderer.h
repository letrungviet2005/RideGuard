#pragma once
#include <Arduino.h>
#include <math.h>
#include "sensor_types.h"
#include "st7789_direct.h"

// =============================================================================
// ST7789 240x240 Minimalist HUD Renderer with Multi-Target Tracking, Smoothing,
// Ego Coordinate Projection, and Dirty-Rectangle Flicker-Free Updates.
//
// Uses hardware-verified St7789Direct driver (10 MHz, SPI_MODE3, MADCTL=0x00).
//
// Visual design (matching reference HUD):
//   - Pure black background (0x0000)
//   - No lane lines, no car sprites, no frames, no grid, no text overlays
//   - EGO: fixed green double upward chevron at top-center (x=120, y=44)
//   - TARGETs: red double upward chevrons positioned relative to EGO:
//       * Left rear  -> left of EGO
//       * Right rear -> right of EGO
//       * Center     -> aligned with EGO x=120
//       * Farther    -> lower Y; closer -> moves up toward EGO
// =============================================================================

class HudRenderer {
public:
  static constexpr int16_t  SCREEN_W         = 240;
  static constexpr int16_t  SCREEN_H         = 240;
  static constexpr int16_t  EGO_X            = 120;
  static constexpr int16_t  EGO_Y            = 44;
  static constexpr int16_t  TARGET_Y_MIN     = 84;   // Closest rear target below EGO
  static constexpr int16_t  TARGET_Y_MAX     = 216;  // Farthest rear target near bottom
  static constexpr int16_t  TARGET_X_MIN     = 26;
  static constexpr int16_t  TARGET_X_MAX     = 214;
  static constexpr int16_t  ICON_HALF_W      = 19;
  static constexpr int16_t  ICON_HALF_H      = 17;

  static constexpr float    MAX_RANGE_M      = 25.0f;
  static constexpr float    MIN_RANGE_M      = 0.5f;
  static constexpr float    MAX_LATERAL_M    = 5.5f;
  static constexpr uint32_t TRACK_TIMEOUT_MS = 650;  // Clear lost target cleanly
  static constexpr uint32_t MAX_EXTRAP_MS    = 160;  // Never extrapolate indefinitely
  static constexpr float    EMA_ALPHA        = 0.38f;
  static constexpr float    REUSE_JUMP_M     = 6.0f; // Detect recycled Target ID jump

  static constexpr uint16_t COLOR_BLACK       = 0x0000;
  static constexpr uint16_t COLOR_GREEN       = 0x07E0;
  static constexpr uint16_t COLOR_GREEN_DEPTH = 0x03A0; // Subtle oblique 3D underside rim
  static constexpr uint16_t COLOR_RED         = 0xF800;
  static constexpr uint16_t COLOR_RED_DEPTH   = 0x8000; // Subtle oblique 3D underside rim

  HudRenderer() : mountOffsetX_(0.0f), mountYawDeg_(0.0f), egoDrawn_(false) {
    reset();
  }

  void setMountCalibration(float offsetXM, float yawDeg) {
    mountOffsetX_ = offsetXM;
    mountYawDeg_  = yawDeg;
  }

  void reset() {
    for (uint8_t i = 0; i < SIM_MAX_TARGETS; ++i) {
      tracks_[i] = Track{};
      prevDraw_[i] = DrawSlot{};
    }
    egoDrawn_ = false;
  }

  // Draws pure black background + fixed green EGO oblique double chevron immediately on boot
  void drawInitialEgo(St7789Direct& tft) {
    reset();
    tft.fillScreen(COLOR_BLACK);
    drawEgoArrowOblique(tft, EGO_X, EGO_Y);
    egoDrawn_ = true;
  }

  // Feed one radar scan (0..4 targets) into multi-target ID tracker
  void ingestRadarFrame(const SimRadarFrame& frame) {
    uint32_t nowMs = frame.rxMillis;

    for (uint8_t i = 0; i < frame.count && i < SIM_MAX_TARGETS; ++i) {
      const RadarTarget& t = frame.targets[i];
      if (t.y <= 0.0f || t.y > 150.0f) continue;

      // Exact HLK-LD2417 polar -> Ego-relative Cartesian projection:
      // Negative angle = left (lat < 0), positive angle = right (lat > 0).
      float thetaRad = ((float)t.ang + mountYawDeg_) * 0.01745329252f;
      float latM = mountOffsetX_ + t.y * sinf(thetaRad);
      float fwdM = t.y * cosf(thetaRad);
      if (fwdM < 0.0f) fwdM = 0.0f;

      int8_t slot = findTrackById(t.id);
      if (slot < 0) {
        slot = allocateSlot(nowMs, fwdM);
      }
      if (slot < 0) continue;

      Track& tr = tracks_[slot];
      bool isReusedId = tr.active && (
          (uint32_t)(nowMs - tr.lastUpdateMs) > TRACK_TIMEOUT_MS ||
          fabsf(fwdM - tr.rawFwdM) > REUSE_JUMP_M ||
          fabsf(latM - tr.rawLatM) > REUSE_JUMP_M);

      if (!tr.active || isReusedId) {
        tr.id           = t.id;
        tr.active       = true;
        tr.rawFwdM      = fwdM;
        tr.rawLatM      = latM;
        tr.smoothFwdM   = fwdM;
        tr.smoothLatM   = latM;
        tr.velFwdMps    = -(t.v / 3.6f); // Approaching decreases fwdM
        tr.velLatMps    = 0.0f;
        tr.speedKmh     = t.v;
        tr.angleDeg     = t.ang;
        tr.lastUpdateMs = nowMs;
      } else {
        float dtS = (float)(nowMs - tr.lastUpdateMs) / 1000.0f;
        if (dtS > 0.005f && dtS < 0.5f) {
          float instVelFwd = (fwdM - tr.rawFwdM) / dtS;
          float instVelLat = (latM - tr.rawLatM) / dtS;
          tr.velFwdMps = 0.5f * tr.velFwdMps + 0.5f * instVelFwd;
          tr.velLatMps = 0.5f * tr.velLatMps + 0.5f * instVelLat;
        }
        tr.rawFwdM      = fwdM;
        tr.rawLatM      = latM;
        tr.smoothFwdM  += EMA_ALPHA * (fwdM - tr.smoothFwdM);
        tr.smoothLatM  += EMA_ALPHA * (latM - tr.smoothLatM);
        tr.speedKmh     = t.v;
        tr.angleDeg     = t.ang;
        tr.lastUpdateMs = nowMs;
      }
    }
  }

  // Render at 25-30 FPS using dirty-rectangle erase/draw (no full fillScreen flicker!)
  HudRenderSnapshot render(St7789Direct& tft, uint32_t nowMs, bool forceClear = false) {
    uint32_t tStart = micros();
    HudRenderSnapshot snap{};

    if (forceClear) {
      tft.fillScreen(COLOR_BLACK);
      for (uint8_t i = 0; i < SIM_MAX_TARGETS; ++i) prevDraw_[i] = DrawSlot{};
      egoDrawn_ = false;
    }

    // 1. Compute smoothed + bounded-interpolated HUD coordinates for all active tracks
    DrawSlot nextDraw[SIM_MAX_TARGETS];
    for (uint8_t i = 0; i < SIM_MAX_TARGETS; ++i) {
      nextDraw[i] = DrawSlot{};
      Track& tr = tracks_[i];
      if (!tr.active) continue;

      uint32_t ageMs = (uint32_t)(nowMs - tr.lastUpdateMs);
      if (ageMs > TRACK_TIMEOUT_MS) {
        tr.active = false;
        continue;
      }

      uint32_t extrapMs = (ageMs < MAX_EXTRAP_MS) ? ageMs : MAX_EXTRAP_MS;
      float dtS = (float)extrapMs / 1000.0f;
      float predFwd = tr.smoothFwdM + tr.velFwdMps * dtS * 0.5f;
      float predLat = tr.smoothLatM + tr.velLatMps * dtS * 0.5f;

      if (predFwd < MIN_RANGE_M) predFwd = MIN_RANGE_M;
      if (predFwd > MAX_RANGE_M) continue;

      int16_t hx = mapLateralToX(predLat);
      int16_t hy = mapForwardToY(predFwd);

      nextDraw[i].visible  = true;
      nextDraw[i].id       = tr.id;
      nextDraw[i].x        = hx;
      nextDraw[i].y        = hy;
      nextDraw[i].fwdM     = predFwd;
      nextDraw[i].latM     = predLat;
      nextDraw[i].speedKmh = tr.speedKmh;
      nextDraw[i].angleDeg = tr.angleDeg;
    }

    // 2. Dirty-rectangle pass: erase ONLY previous target rects that moved or disappeared
    bool egoDirty = !egoDrawn_;
    for (uint8_t i = 0; i < SIM_MAX_TARGETS; ++i) {
      const DrawSlot& oldS = prevDraw_[i];
      const DrawSlot& newS = nextDraw[i];
      bool moved = oldS.visible && (!newS.visible || abs(oldS.x - newS.x) >= 1 || abs(oldS.y - newS.y) >= 1);
      if (moved) {
        eraseChevronBox(tft, oldS.x, oldS.y);
        if (boxesOverlap(oldS.x, oldS.y, EGO_X, EGO_Y)) {
          egoDirty = true;
        }
      }
    }

    // 3. Draw EGO green oblique double chevron if needed (top-center fixed, never rotates)
    if (egoDirty) {
      drawEgoArrowOblique(tft, EGO_X, EGO_Y);
      egoDrawn_ = true;
    }

    // 4. Draw all visible target red oblique double chevrons & populate snapshot for PC sync
    for (uint8_t i = 0; i < SIM_MAX_TARGETS; ++i) {
      const DrawSlot& newS = nextDraw[i];
      const DrawSlot& oldS = prevDraw_[i];
      if (newS.visible) {
        bool needDraw = !oldS.visible || abs(oldS.x - newS.x) >= 1 || abs(oldS.y - newS.y) >= 1 || forceClear;
        if (!needDraw) {
          for (uint8_t j = 0; j < SIM_MAX_TARGETS; ++j) {
            if (j != i && prevDraw_[j].visible &&
                (!nextDraw[j].visible || prevDraw_[j].x != nextDraw[j].x || prevDraw_[j].y != nextDraw[j].y) &&
                boxesOverlap(prevDraw_[j].x, prevDraw_[j].y, newS.x, newS.y)) {
              needDraw = true;
              break;
            }
          }
        }
        if (needDraw) {
          drawTargetArrowOblique(tft, newS.x, newS.y);
        }
        if (snap.count < SIM_MAX_TARGETS) {
          HudRenderedTarget& out = snap.targets[snap.count++];
          out.id       = newS.id;
          out.active   = true;
          out.hudX     = newS.x;
          out.hudY     = newS.y;
          out.fwdM     = newS.fwdM;
          out.latM     = newS.latM;
          out.speedKmh = newS.speedKmh;
          out.angleDeg = newS.angleDeg;
        }
      }
      prevDraw_[i] = newS;
    }

    snap.renderTimeUs = (uint32_t)(micros() - tStart);
    return snap;
  }

  static int16_t mapLateralToX(float latM) {
    float clamped = latM;
    if (clamped < -MAX_LATERAL_M) clamped = -MAX_LATERAL_M;
    if (clamped >  MAX_LATERAL_M) clamped =  MAX_LATERAL_M;
    float norm = clamped / MAX_LATERAL_M;
    int16_t x = (int16_t)lroundf((float)EGO_X + norm * (float)(TARGET_X_MAX - EGO_X));
    if (x < TARGET_X_MIN) x = TARGET_X_MIN;
    if (x > TARGET_X_MAX) x = TARGET_X_MAX;
    return x;
  }

  static int16_t mapForwardToY(float fwdM) {
    float clamped = fwdM;
    if (clamped < MIN_RANGE_M) clamped = MIN_RANGE_M;
    if (clamped > MAX_RANGE_M) clamped = MAX_RANGE_M;
    float norm = (clamped - MIN_RANGE_M) / (MAX_RANGE_M - MIN_RANGE_M);
    int16_t y = (int16_t)lroundf((float)TARGET_Y_MIN + norm * (float)(TARGET_Y_MAX - TARGET_Y_MIN));
    if (y < TARGET_Y_MIN) y = TARGET_Y_MIN;
    if (y > TARGET_Y_MAX) y = TARGET_Y_MAX;
    return y;
  }

private:
  struct Track {
    uint8_t  id = 0;
    bool     active = false;
    float    rawFwdM = 0.0f;
    float    rawLatM = 0.0f;
    float    smoothFwdM = 0.0f;
    float    smoothLatM = 0.0f;
    float    velFwdMps = 0.0f;
    float    velLatMps = 0.0f;
    float    speedKmh = 0.0f;
    int16_t  angleDeg = 0;
    uint32_t lastUpdateMs = 0;
  };

  struct DrawSlot {
    bool    visible = false;
    uint8_t id = 0;
    int16_t x = 0;
    int16_t y = 0;
    float   fwdM = 0.0f;
    float   latM = 0.0f;
    float   speedKmh = 0.0f;
    int16_t angleDeg = 0;
  };

  int8_t findTrackById(uint8_t id) const {
    for (uint8_t i = 0; i < SIM_MAX_TARGETS; ++i) {
      if (tracks_[i].active && tracks_[i].id == id) return (int8_t)i;
    }
    return -1;
  }

  int8_t allocateSlot(uint32_t nowMs, float newFwdM) const {
    for (uint8_t i = 0; i < SIM_MAX_TARGETS; ++i) {
      if (!tracks_[i].active || (uint32_t)(nowMs - tracks_[i].lastUpdateMs) > TRACK_TIMEOUT_MS) {
        return (int8_t)i;
      }
    }
    int8_t farthestIdx = -1;
    float maxFwd = newFwdM;
    for (uint8_t i = 0; i < SIM_MAX_TARGETS; ++i) {
      if (tracks_[i].smoothFwdM > maxFwd) {
        maxFwd = tracks_[i].smoothFwdM;
        farthestIdx = (int8_t)i;
      }
    }
    return farthestIdx;
  }

  static bool boxesOverlap(int16_t ax, int16_t ay, int16_t bx, int16_t by) {
    return (abs(ax - bx) <= (ICON_HALF_W * 2 + 2)) && (abs(ay - by) <= (ICON_HALF_H * 2 + 2));
  }

  static void eraseChevronBox(St7789Direct& tft, int16_t cx, int16_t cy) {
    int16_t x0 = cx - ICON_HALF_W - 1;
    int16_t y0 = cy - ICON_HALF_H - 1;
    int16_t w  = (ICON_HALF_W + 1) * 2;
    int16_t h  = (ICON_HALF_H + 1) * 2;
    if (x0 < 0) { w += x0; x0 = 0; }
    if (y0 < 0) { h += y0; y0 = 0; }
    if (x0 + w > SCREEN_W) w = SCREEN_W - x0;
    if (y0 + h > SCREEN_H) h = SCREEN_H - y0;
    if (w > 0 && h > 0) tft.fillRect(x0, y0, w, h, COLOR_BLACK);
  }

  // Renders one swept-back perspective chevron wing pair (4 triangles, zero overlap artifacts)
  static void drawObliqueChevronLayer(St7789Direct& tft, int16_t cx, int16_t cy,
                                      int16_t tipDy, int16_t notchDy,
                                      int16_t outerDx, int16_t outerDy,
                                      int16_t innerDx, int16_t innerDy,
                                      uint16_t color) {
    const int16_t ax = cx, ay = cy + tipDy;
    const int16_t nx = cx, ny = cy + notchDy;
    const int16_t lox = cx - outerDx, loy = cy + outerDy;
    const int16_t lix = cx - innerDx, liy = cy + innerDy;
    const int16_t rox = cx + outerDx, roy = cy + outerDy;
    const int16_t rix = cx + innerDx, riy = cy + innerDy;

    // Left swept wing
    tft.fillTriangle(ax, ay, lox, loy, lix, liy, color);
    tft.fillTriangle(ax, ay, lix, liy, nx, ny, color);
    // Right swept wing
    tft.fillTriangle(ax, ay, rix, riy, rox, roy, color);
    tft.fillTriangle(ax, ay, nx, ny, rix, riy, color);
  }

  // Slightly oblique top-down perspective double-chevron:
  //   - Front chevron narrower & foreshortened (converges toward horizon)
  //   - Rear chevron wider & slightly bolder (flares toward viewer)
  //   - 2px subtle darker underside rim adds crisp 3D depth on pure black HUD
  static void drawObliqueDoubleChevron(St7789Direct& tft, int16_t cx, int16_t cy,
                                       uint16_t mainColor, uint16_t depthColor) {
    // 1. Front (upper) chevron: narrower span (+-13 px), thinner profile (5 px)
    drawObliqueChevronLayer(tft, cx, cy + 2, -13, -8, 13, -1,  9,  1, depthColor);
    drawObliqueChevronLayer(tft, cx, cy,     -13, -8, 13, -1,  9,  1, mainColor);

    // 2. Rear (lower) chevron: wider flared tail (+-18 px), bolder profile (6 px)
    drawObliqueChevronLayer(tft, cx, cy + 2,  -3,  3, 18, 11, 12, 13, depthColor);
    drawObliqueChevronLayer(tft, cx, cy,      -3,  3, 18, 11, 12, 13, mainColor);
  }

public:
  // Dedicated helper: EGO motorcycle icon (green oblique double-chevron, always upright)
  static void drawEgoArrowOblique(St7789Direct& tft, int16_t cx, int16_t cy) {
    drawObliqueDoubleChevron(tft, cx, cy, COLOR_GREEN, COLOR_GREEN_DEPTH);
  }

  // Dedicated helper: Rear target vehicle icon (red oblique double-chevron)
  static void drawTargetArrowOblique(St7789Direct& tft, int16_t cx, int16_t cy) {
    drawObliqueDoubleChevron(tft, cx, cy, COLOR_RED, COLOR_RED_DEPTH);
  }

private:

  Track    tracks_[SIM_MAX_TARGETS];
  DrawSlot prevDraw_[SIM_MAX_TARGETS];
  float    mountOffsetX_;
  float    mountYawDeg_;
  bool     egoDrawn_;
};
