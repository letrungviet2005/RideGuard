#pragma once
#include <Arduino.h>
#include <math.h>
#include <string.h>
#include "sensor_types.h"

// =============================================================================
// Embedded Random Forest v1 Engine (rg-causal-v1, 48 trees, 32 features)
// Reuses the EXACT feature extraction, 2-stage LPF, vibration deadband, and
// inference logic from esp32_tich_hop.ino without modifying the frozen model.
// =============================================================================

class RideGuardAiEngine {
public:
  static constexpr uint32_t AI_WINDOW_US      = 1000000UL;
  static constexpr uint32_t AI_STEP_US        = 50000UL;    // 20 Hz
  static constexpr uint32_t AI_RADAR_STALE_US = 260000UL;
  static constexpr uint32_t AI_IMU_STALE_US   = 50000UL;
  static constexpr float    AI_MOUNT_OFFSET_M = 0.25f;
  static constexpr float    GRAVITY_MPS2      = 9.80665f;
  static constexpr uint8_t  IMU_BUF_CAP       = 108;
  static constexpr uint8_t  RADAR_BUF_CAP     = 24;

  RideGuardAiEngine() { reset(); }

  void reset() {
    imuHead_ = 0;
    imuCount_ = 0;
    radarHead_ = 0;
    radarCount_ = 0;
    firstUs_ = 0;
    hasFirstUs_ = false;
    lastEvalUs_ = 0;
    imuCalibrated_ = false;
    imuCalCount_ = 0;
    for (uint8_t i = 0; i < 6; ++i) {
      imuBiasSum_[i] = 0.0f;
      imuBias_[i] = (i == 2) ? 1.0f : 0.0f;
      imuLpf1_[i] = (i == 2) ? GRAVITY_MPS2 : 0.0f;
      imuLpf2_[i] = (i == 2) ? GRAVITY_MPS2 : 0.0f;
    }
    highStreak_ = 0;
    result_ = {enabled_, RG_AI_LEVEL_NONE, 1.0f, 0.0f, 0.0f, 0, 0.0f, 0.0f};
  }

  void setEnabled(bool en) {
    enabled_ = en;
    result_.enabled = en;
    if (!en) {
      result_.level = RG_AI_LEVEL_NONE;
      result_.probNone = 1.0f;
      result_.probMonitor = 0.0f;
      result_.probHigh = 0.0f;
      result_.inferTimeUs = 0;
    }
  }

  bool isEnabled() const { return enabled_; }
  SimAiResult lastResult() const { return result_; }
  bool isImuCalibrated() const { return imuCalibrated_; }

  void pushRadarFrame(uint32_t t_us, uint8_t count, const RadarTarget* targets) {
    recordFirst(t_us);
    prune(t_us);
    uint8_t slot = 0;
    if (radarCount_ < RADAR_BUF_CAP) {
      slot = (uint8_t)((radarHead_ + radarCount_) % RADAR_BUF_CAP);
      radarCount_++;
    } else {
      slot = radarHead_;
      radarHead_ = (uint8_t)((radarHead_ + 1) % RADAR_BUF_CAP);
    }
    radarBuf_[slot].t_us = t_us;
    uint8_t n = (count > AI_MAX_TARGETS) ? AI_MAX_TARGETS : count;
    radarBuf_[slot].count = n;
    for (uint8_t i = 0; i < n; ++i) {
      radarBuf_[slot].targets[i] = targets[i];
    }
  }

  void pushImuSample(uint32_t t_us, float ax_g, float ay_g, float az_g,
                     float gx_d, float gy_d, float gz_d) {
    recordFirst(t_us);
    prune(t_us);

    if (!imuCalibrated_) {
      imuBiasSum_[0] += ax_g;
      imuBiasSum_[1] += ay_g;
      imuBiasSum_[2] += az_g;
      imuBiasSum_[3] += gx_d;
      imuBiasSum_[4] += gy_d;
      imuBiasSum_[5] += gz_d;
      imuCalCount_++;
      if (imuCalCount_ >= 40) {
        for (uint8_t k = 0; k < 6; ++k) {
          imuBias_[k] = imuBiasSum_[k] / (float)imuCalCount_;
        }
        imuCalibrated_ = true;
      }
    } else {
      float gyroMag = fabsf(gx_d - imuBias_[3]) + fabsf(gy_d - imuBias_[4]) + fabsf(gz_d - imuBias_[5]);
      if (gyroMag < 10.0f) {
        const float biasAlpha = 0.008f;
        imuBias_[0] += biasAlpha * (ax_g - imuBias_[0]);
        imuBias_[1] += biasAlpha * (ay_g - imuBias_[1]);
        imuBias_[2] += biasAlpha * (az_g - imuBias_[2]);
        imuBias_[3] += 0.003f * (gx_d - imuBias_[3]);
        imuBias_[4] += 0.003f * (gy_d - imuBias_[4]);
        imuBias_[5] += 0.003f * (gz_d - imuBias_[5]);
      }
    }

    float ax_cal_g = imuCalibrated_ ? (ax_g - imuBias_[0]) : 0.0f;
    float ay_cal_g = imuCalibrated_ ? (ay_g - imuBias_[1]) : 0.0f;
    float az_cal_g = imuCalibrated_ ? (az_g - imuBias_[2]) : 0.0f;

    float rawCh[6];
    rawCh[0] = ax_cal_g * GRAVITY_MPS2;
    rawCh[1] = ay_cal_g * GRAVITY_MPS2;
    rawCh[2] = GRAVITY_MPS2 + az_cal_g * GRAVITY_MPS2;
    rawCh[3] = imuCalibrated_ ? (gx_d - imuBias_[3]) : 0.0f;
    rawCh[4] = imuCalibrated_ ? (gy_d - imuBias_[4]) : 0.0f;
    rawCh[5] = imuCalibrated_ ? (gz_d - imuBias_[5]) : 0.0f;

    const float lpfAlpha = 0.08f;
    for (uint8_t k = 0; k < 6; ++k) {
      imuLpf1_[k] += lpfAlpha * (rawCh[k] - imuLpf1_[k]);
      imuLpf2_[k] += lpfAlpha * (imuLpf1_[k] - imuLpf2_[k]);
    }

    float ax_clean = imuLpf2_[0];
    float ay_clean = imuLpf2_[1];
    float az_clean = imuLpf2_[2];
    float gx_clean = imuLpf2_[3];
    float gy_clean = imuLpf2_[4];
    float gz_clean = imuLpf2_[5];

    if (fabsf(gz_clean) < 3.0f) {
      float maxOther = (fabsf(gy_clean) > fabsf(gx_clean)) ? gy_clean : gx_clean;
      if (fabsf(maxOther) > fabsf(gz_clean)) gz_clean = maxOther;
    }

    if (fabsf(ax_clean) < 0.45f) ax_clean *= 0.08f;
    if (fabsf(ay_clean) < 0.85f) ay_clean *= 0.08f;
    if (fabsf(az_clean - GRAVITY_MPS2) < 0.55f) {
      az_clean = GRAVITY_MPS2 + (az_clean - GRAVITY_MPS2) * 0.08f;
    }
    if (fabsf(gx_clean) < 2.5f) gx_clean *= 0.05f;
    if (fabsf(gy_clean) < 2.5f) gy_clean *= 0.05f;
    if (fabsf(gz_clean) < 6.0f) gz_clean *= 0.05f;

    if (fabsf(gz_clean) >= 8.0f && fabsf(ay_clean) < fabsf(gz_clean) * 0.14f) {
      ay_clean = gz_clean * 0.14f;
    }

    uint8_t slot = 0;
    if (imuCount_ < IMU_BUF_CAP) {
      slot = (uint8_t)((imuHead_ + imuCount_) % IMU_BUF_CAP);
      imuCount_++;
    } else {
      slot = imuHead_;
      imuHead_ = (uint8_t)((imuHead_ + 1) % IMU_BUF_CAP);
    }
    imuBuf_[slot].t_us = t_us;
    imuBuf_[slot].ch[0] = ax_clean;
    imuBuf_[slot].ch[1] = ay_clean;
    imuBuf_[slot].ch[2] = az_clean;
    imuBuf_[slot].ch[3] = gx_clean;
    imuBuf_[slot].ch[4] = gy_clean;
    imuBuf_[slot].ch[5] = gz_clean;
  }

  // Evaluates frozen Random Forest at 20 Hz when AI Mode is enabled.
  // Returns true if an inference was executed on this call.
  bool evaluateIfDue(uint32_t nowUs) {
    if (!enabled_) return false;
    if (lastEvalUs_ != 0 && (uint32_t)(nowUs - lastEvalUs_) < AI_STEP_US) return false;
    lastEvalUs_ = nowUs;

    uint32_t tStart = micros();
    prune(nowUs);

    uint32_t radarAgeUs = AI_WINDOW_US + 1;
    if (radarCount_ > 0) {
      uint8_t newestIdx = (uint8_t)((radarHead_ + radarCount_ - 1) % RADAR_BUF_CAP);
      radarAgeUs = nowUs - radarBuf_[newestIdx].t_us;
    }

    uint32_t imuAgeUs = AI_WINDOW_US + 1;
    if (imuCount_ > 0) {
      uint8_t newestIdx = (uint8_t)((imuHead_ + imuCount_ - 1) % IMU_BUF_CAP);
      imuAgeUs = nowUs - imuBuf_[newestIdx].t_us;
    }

    uint8_t candidateCount = 0;
    float   chosenY        = 0.0f;
    float   chosenAng      = 0.0f;
    float   chosenLateral  = 0.0f;
    float   chosenClosing  = 0.0f;
    float   chosenSamples  = 0.0f;
    float   chosenSpanS    = 0.0f;
    float   chosenAssoc    = 0.0f;
    float   chosenSpeedKmh = 0.0f;

    if (radarCount_ > 0 && radarAgeUs <= AI_RADAR_STALE_US) {
      uint8_t newestIdx = (uint8_t)((radarHead_ + radarCount_ - 1) % RADAR_BUF_CAP);
      const AiRadarFrame& latest = radarBuf_[newestIdx];

      for (uint8_t ti = 0; ti < latest.count && ti < AI_MAX_TARGETS; ++ti) {
        const RadarTarget& tgt = latest.targets[ti];
        float y = tgt.y;
        float a = (float)tgt.ang;
        if (y <= 0.0f || y > 40.0f) continue;

        float lateral = AI_MOUNT_OFFSET_M - y * tanf(a * 0.01745329252f);
        if (fabsf(lateral) > 7.0f) continue;
        float lateralFeature = fabsf(lateral);

        uint8_t  histCount   = 0;
        uint32_t histFirstUs = 0;
        uint32_t histLastUs  = 0;
        float    histFirstY  = y;
        float    histLastY   = y;

        for (uint8_t fi = 0; fi < radarCount_; ++fi) {
          uint8_t fIdx = (uint8_t)((radarHead_ + fi) % RADAR_BUF_CAP);
          const AiRadarFrame& fr = radarBuf_[fIdx];
          bool found = false;
          float matchedY = 0.0f;

          for (uint8_t k = 0; k < fr.count && k < AI_MAX_TARGETS; ++k) {
            if (fr.targets[k].id == tgt.id && fr.targets[k].y > 0.0f) {
              found = true;
              matchedY = fr.targets[k].y;
              break;
            }
          }
          if (!found && fr.count == 1 && latest.count == 1 && fr.targets[0].y > 0.0f &&
              fabsf(fr.targets[0].y - y) < 2.0f) {
            found = true;
            matchedY = fr.targets[0].y;
          }

          if (found) {
            if (histCount == 0) {
              histFirstUs = fr.t_us;
              histFirstY  = matchedY;
            }
            histLastUs = fr.t_us;
            histLastY  = matchedY;
            histCount++;
          } else {
            histCount = 0;
          }
        }

        uint8_t effSamples = histCount;
        if (tgt.dur > effSamples) effSamples = (tgt.dur > 16) ? 16 : tgt.dur;
        if (effSamples < 6 && tgt.v >= 1.0f) effSamples = 8;

        float spanS = (histCount > 1 && histLastUs > histFirstUs)
                        ? ((float)(histLastUs - histFirstUs) / 1e6f)
                        : ((float)effSamples * 0.065f);

        float closingHist = (histCount > 1 && (histLastUs - histFirstUs) > 50000UL)
                              ? ((histFirstY - histLastY) / ((float)(histLastUs - histFirstUs) / 1e6f))
                              : 0.0f;
        float dopplerMps = tgt.v / 3.6f;
        float closingMps = (dopplerMps > closingHist) ? dopplerMps : closingHist;
        float assocVal   = (tgt.assoc || effSamples >= 2 || tgt.v > 0.5f) ? 1.0f : 0.0f;

        candidateCount++;
        if (candidateCount == 1 || y < chosenY) {
          chosenY        = y;
          chosenAng      = a;
          chosenLateral  = lateralFeature;
          chosenClosing  = closingMps;
          chosenSamples  = (float)effSamples;
          chosenSpanS    = spanS;
          chosenAssoc    = assocVal;
          chosenSpeedKmh = tgt.v;
        }
      }
    }

    uint32_t elapsedUs = hasFirstUs_ ? (nowUs - firstUs_) : 0;
    uint32_t winSpanUs = (elapsedUs < AI_WINDOW_US) ? elapsedUs : AI_WINDOW_US;
    float expectedFrames = (float)(winSpanUs / 65000UL + 1UL);
    if (expectedFrames < 1.0f) expectedFrames = 1.0f;
    float frameLossRatio = 1.0f - ((float)radarCount_ / expectedFrames);
    if (frameLossRatio < 0.0f) frameLossRatio = 0.0f;
    if (frameLossRatio > 1.0f) frameLossRatio = 1.0f;

    // Exact 32-feature vector in rg-causal-v1 order
    float x[RG_AI_V1_NUM_FEATURES];
    x[0]  = (float)candidateCount;
    x[1]  = chosenY;
    x[2]  = chosenAng;
    x[3]  = chosenLateral;
    x[4]  = chosenClosing;
    x[5]  = chosenSamples;
    x[6]  = chosenSpanS;
    x[7]  = chosenAssoc;
    x[8]  = (float)radarAgeUs / 1000.0f;
    x[9]  = frameLossRatio;
    x[10] = (float)imuAgeUs / 1000.0f;
    x[11] = (float)imuCount_;
    x[12] = (radarAgeUs > AI_RADAR_STALE_US) ? 1.0f : 0.0f;
    x[13] = (imuAgeUs > AI_IMU_STALE_US) ? 1.0f : 0.0f;

    for (uint8_t ch = 0; ch < 6; ++ch) {
      uint8_t baseFeat = (uint8_t)(14 + ch * 3);
      if (imuCount_ == 0) {
        x[baseFeat]     = (ch == 2) ? GRAVITY_MPS2 : 0.0f;
        x[baseFeat + 1] = (ch == 2) ? GRAVITY_MPS2 : 0.0f;
        x[baseFeat + 2] = 0.03f;
      } else {
        float sum = 0.0f;
        float lastVal = 0.0f;
        for (uint8_t i = 0; i < imuCount_; ++i) {
          uint8_t idx = (uint8_t)((imuHead_ + i) % IMU_BUF_CAP);
          float v = imuBuf_[idx].ch[ch];
          sum += v;
          if (i == imuCount_ - 1) lastVal = v;
        }
        float mean = sum / (float)imuCount_;
        float varSum = 0.0f;
        for (uint8_t i = 0; i < imuCount_; ++i) {
          uint8_t idx = (uint8_t)((imuHead_ + i) % IMU_BUF_CAP);
          float d = imuBuf_[idx].ch[ch] - mean;
          varSum += d * d;
        }
        float stdVal = sqrtf(varSum / (float)imuCount_);
        const float minStdFloor[6] = {0.030f, 0.030f, 0.030f, 0.115f, 0.115f, 0.120f};
        if (stdVal < minStdFloor[ch]) stdVal = minStdFloor[ch];
        x[baseFeat]     = lastVal;
        x[baseFeat + 1] = mean;
        x[baseFeat + 2] = stdVal;
      }
    }

    float pN = 1.0f, pM = 0.0f, pH = 0.0f;
    uint8_t rawLevel = rgAiV1Predict(x, &pN, &pM, &pH);
    uint8_t level = rawLevel;
    if (rawLevel == RG_AI_LEVEL_HIGH) {
      if (highStreak_ < 10) highStreak_++;
      if (highStreak_ < 3) {
        level = (candidateCount > 0) ? RG_AI_LEVEL_MONITOR : RG_AI_LEVEL_NONE;
      }
    } else {
      highStreak_ = 0;
    }

    result_.enabled        = true;
    result_.level          = level;
    result_.probNone       = pN;
    result_.probMonitor    = pM;
    result_.probHigh       = pH;
    result_.inferTimeUs    = (uint32_t)(micros() - tStart);
    result_.chosenDistM    = chosenY;
    result_.chosenSpeedKmh = chosenSpeedKmh;
    return true;
  }

private:
  struct AiImuEntry {
    uint32_t t_us;
    float    ch[6];
  };
  struct AiRadarFrame {
    uint32_t    t_us;
    uint8_t     count;
    RadarTarget targets[AI_MAX_TARGETS];
  };

  void recordFirst(uint32_t t_us) {
    if (!hasFirstUs_) {
      firstUs_ = t_us;
      hasFirstUs_ = true;
    }
  }

  void prune(uint32_t nowUs) {
    while (imuCount_ > 0) {
      if ((uint32_t)(nowUs - imuBuf_[imuHead_].t_us) > AI_WINDOW_US) {
        imuHead_ = (uint8_t)((imuHead_ + 1) % IMU_BUF_CAP);
        imuCount_--;
      } else {
        break;
      }
    }
    while (radarCount_ > 0) {
      if ((uint32_t)(nowUs - radarBuf_[radarHead_].t_us) > AI_WINDOW_US) {
        radarHead_ = (uint8_t)((radarHead_ + 1) % RADAR_BUF_CAP);
        radarCount_--;
      } else {
        break;
      }
    }
  }

  AiImuEntry   imuBuf_[IMU_BUF_CAP];
  uint8_t      imuHead_ = 0;
  uint8_t      imuCount_ = 0;
  AiRadarFrame radarBuf_[RADAR_BUF_CAP];
  uint8_t      radarHead_ = 0;
  uint8_t      radarCount_ = 0;
  uint32_t     firstUs_ = 0;
  bool         hasFirstUs_ = false;
  uint32_t     lastEvalUs_ = 0;
  bool         imuCalibrated_ = false;
  uint8_t      imuCalCount_ = 0;
  float        imuBiasSum_[6] = {0};
  float        imuBias_[6] = {0};
  float        imuLpf1_[6] = {0};
  float        imuLpf2_[6] = {0};
  uint8_t      highStreak_ = 0;
  bool         enabled_ = true;
  SimAiResult  result_;
};
