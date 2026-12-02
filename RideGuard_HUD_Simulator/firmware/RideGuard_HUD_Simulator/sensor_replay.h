#pragma once
#include <Arduino.h>
#include <stdlib.h>
#include <string.h>
#include "sensor_types.h"

// =============================================================================
// SensorReplayAdapter: Non-blocking USB Serial line parser with XOR-8 checksum.
//
// Wire framing (PC -> ESP32):
//   $RADAR,<seq>,<ts_us>,<n>,<id1>,<dir1>,<y1_m>,<v1_kmh>,<ang1>,<assoc1>,<dur1>,...*<HH>\n
//   $IMU,<seq>,<ts_us>,<ax_g>,<ay_g>,<az_g>,<gx_dps>,<gy_dps>,<gz_dps>,<temp_c>*<HH>\n
//   $CTRL,<seq>,<ts_us>,<CMD>[,<arg1>[,<arg2>]]*<HH>\n
//
// Wire framing (ESP32 -> PC):
//   $ACK,<seq>,<ts_us>,<status>*<HH>\n
//   $ERR,<seq>,<ts_us>,<reason>*<HH>\n
//   $HUD,<seq>,<ts_us>,<ai_en>,<ai_lvl>,<pN>,<pM>,<pH>,<infer_us>,<render_us>,<n>,<id1>,<x1>,<y1>,<fwd1>,<lat1>,<v1>,<ang1>,...*<HH>\n
// =============================================================================

enum class ReplayMsgType : uint8_t { NONE = 0, RADAR, IMU, CTRL };

struct ReplayControlCmd {
  uint32_t seq;
  uint32_t timestampUs;
  char     cmd[16];
  char     arg1[24];
  char     arg2[24];
};

class SensorReplayAdapter {
public:
  static constexpr size_t LINE_CAP = 320;

  SensorReplayAdapter() : lineLen_(0), overflow_(false), rxOk_(0), rxErr_(0) {}

  static uint8_t computeCrc(const char* body, size_t len) {
    uint8_t crc = 0;
    for (size_t i = 0; i < len; ++i) crc ^= (uint8_t)body[i];
    return crc;
  }

  static void sendFramed(Stream& out, const char* body) {
    uint8_t crc = computeCrc(body, strlen(body));
    char tail[8];
    snprintf(tail, sizeof(tail), "*%02X\n", crc);
    out.write('$');
    out.write((const uint8_t*)body, strlen(body));
    out.write((const uint8_t*)tail, strlen(tail));
  }

  static void sendAck(Stream& out, uint32_t seq, uint32_t tsUs, const char* status) {
    char buf[96];
    snprintf(buf, sizeof(buf), "ACK,%lu,%lu,%s", (unsigned long)seq, (unsigned long)tsUs, status);
    sendFramed(out, buf);
  }

  static void sendErr(Stream& out, uint32_t seq, uint32_t tsUs, const char* reason) {
    char buf[96];
    snprintf(buf, sizeof(buf), "ERR,%lu,%lu,%s", (unsigned long)seq, (unsigned long)tsUs, reason);
    sendFramed(out, buf);
  }

  static void sendHudState(Stream& out, uint32_t seq, uint32_t tsUs,
                           const SimAiResult& ai, const HudRenderSnapshot& hud) {
    char buf[320];
    int n = snprintf(buf, sizeof(buf),
                     "HUD,%lu,%lu,%u,%u,%.2f,%.2f,%.2f,%lu,%lu,%u",
                     (unsigned long)seq, (unsigned long)tsUs,
                     ai.enabled ? 1u : 0u, (unsigned)ai.level,
                     (double)ai.probNone, (double)ai.probMonitor, (double)ai.probHigh,
                     (unsigned long)ai.inferTimeUs, (unsigned long)hud.renderTimeUs,
                     (unsigned)hud.count);
    for (uint8_t i = 0; i < hud.count && i < SIM_MAX_TARGETS && n < (int)sizeof(buf) - 48; ++i) {
      const HudRenderedTarget& t = hud.targets[i];
      n += snprintf(buf + n, sizeof(buf) - (size_t)n,
                    ",%u,%d,%d,%.2f,%.2f,%.1f,%d",
                    (unsigned)t.id, (int)t.hudX, (int)t.hudY,
                    (double)t.fwdM, (double)t.latM, (double)t.speedKmh, (int)t.angleDeg);
    }
    sendFramed(out, buf);
  }

  // Non-blocking serial poll: reads available bytes and returns at most one parsed message per call.
  ReplayMsgType poll(Stream& in, Stream& errOut,
                     SimRadarFrame& outRadar,
                     SimImuSample& outImu,
                     ReplayControlCmd& outCtrl) {
    while (in.available() > 0) {
      char ch = (char)in.read();
      if (ch == '\r') continue;
      if (ch == '\n') {
        if (overflow_) {
          overflow_ = false;
          lineLen_ = 0;
          rxErr_++;
          sendErr(errOut, 0, micros(), "OVERFLOW");
          continue;
        }
        lineBuf_[lineLen_] = '\0';
        size_t len = lineLen_;
        lineLen_ = 0;
        if (len == 0) continue;
        ReplayMsgType msg = parseLine(lineBuf_, len, errOut, outRadar, outImu, outCtrl);
        if (msg != ReplayMsgType::NONE) {
          rxOk_++;
          return msg;
        }
        rxErr_++;
        continue;
      }
      if (lineLen_ < LINE_CAP - 1) {
        lineBuf_[lineLen_++] = ch;
      } else {
        overflow_ = true;
      }
    }
    return ReplayMsgType::NONE;
  }

  uint32_t rxOkCount() const { return rxOk_; }
  uint32_t rxErrCount() const { return rxErr_; }

private:
  static bool parseHexByte(const char* s, uint8_t& out) {
    if (!s || !s[0] || !s[1] || s[2] != '\0') return false;
    auto hexVal = [](char c) -> int {
      if (c >= '0' && c <= '9') return c - '0';
      if (c >= 'A' && c <= 'F') return c - 'A' + 10;
      if (c >= 'a' && c <= 'f') return c - 'a' + 10;
      return -1;
    };
    int hi = hexVal(s[0]);
    int lo = hexVal(s[1]);
    if (hi < 0 || lo < 0) return false;
    out = (uint8_t)((hi << 4) | lo);
    return true;
  }

  static uint8_t splitCsv(char* s, char* tokens[], uint8_t maxTokens) {
    uint8_t count = 0;
    char* p = s;
    while (count < maxTokens) {
      tokens[count++] = p;
      char* comma = strchr(p, ',');
      if (!comma) break;
      *comma = '\0';
      p = comma + 1;
    }
    return count;
  }

  ReplayMsgType parseLine(char* line, size_t len, Stream& errOut,
                          SimRadarFrame& outRadar, SimImuSample& outImu, ReplayControlCmd& outCtrl) {
    if (len < 6 || line[0] != '$') {
      sendErr(errOut, 0, micros(), "FMT");
      return ReplayMsgType::NONE;
    }
    char* star = strrchr(line, '*');
    if (!star || star <= line + 1) {
      sendErr(errOut, 0, micros(), "FMT");
      return ReplayMsgType::NONE;
    }
    uint8_t expectedCrc = 0;
    if (!parseHexByte(star + 1, expectedCrc)) {
      sendErr(errOut, 0, micros(), "CRC");
      return ReplayMsgType::NONE;
    }
    size_t bodyLen = (size_t)(star - (line + 1));
    uint8_t actualCrc = computeCrc(line + 1, bodyLen);
    if (actualCrc != expectedCrc) {
      sendErr(errOut, 0, micros(), "CRC");
      return ReplayMsgType::NONE;
    }
    *star = '\0';

    char* tok[36];
    uint8_t nt = splitCsv(line + 1, tok, 36);
    if (nt < 4) {
      sendErr(errOut, 0, micros(), "FMT");
      return ReplayMsgType::NONE;
    }

    uint32_t seq  = (uint32_t)strtoul(tok[1], nullptr, 10);
    uint32_t tsUs = (uint32_t)strtoul(tok[2], nullptr, 10);

    if (strcmp(tok[0], "RADAR") == 0) {
      uint8_t n = (uint8_t)strtoul(tok[3], nullptr, 10);
      if (n > SIM_MAX_TARGETS || nt < (uint8_t)(4 + n * 7)) {
        sendErr(errOut, seq, tsUs, "FMT");
        return ReplayMsgType::NONE;
      }
      outRadar = SimRadarFrame{};
      outRadar.seq         = seq;
      outRadar.timestampUs = tsUs;
      outRadar.rxMillis    = millis();
      outRadar.count       = n;
      for (uint8_t i = 0; i < n; ++i) {
        uint8_t b = (uint8_t)(4 + i * 7);
        RadarTarget& t = outRadar.targets[i];
        t.id    = (uint8_t)strtoul(tok[b + 0], nullptr, 10);
        t.dir   = (uint8_t)strtoul(tok[b + 1], nullptr, 10);
        t.y     = strtof(tok[b + 2], nullptr);
        t.v     = strtof(tok[b + 3], nullptr);
        t.ang   = (int16_t)strtol(tok[b + 4], nullptr, 10);
        t.assoc = (uint8_t)strtoul(tok[b + 5], nullptr, 10);
        t.dur   = (uint8_t)strtoul(tok[b + 6], nullptr, 10);
      }
      return ReplayMsgType::RADAR;
    }

    if (strcmp(tok[0], "IMU") == 0) {
      if (nt < 10) {
        sendErr(errOut, seq, tsUs, "FMT");
        return ReplayMsgType::NONE;
      }
      outImu = SimImuSample{};
      outImu.seq         = seq;
      outImu.timestampUs = tsUs;
      outImu.rxMillis    = millis();
      outImu.ax_g        = strtof(tok[3], nullptr);
      outImu.ay_g        = strtof(tok[4], nullptr);
      outImu.az_g        = strtof(tok[5], nullptr);
      outImu.gx_dps      = strtof(tok[6], nullptr);
      outImu.gy_dps      = strtof(tok[7], nullptr);
      outImu.gz_dps      = strtof(tok[8], nullptr);
      outImu.temp_c      = strtof(tok[9], nullptr);
      outImu.valid       = true;
      return ReplayMsgType::IMU;
    }

    if (strcmp(tok[0], "CTRL") == 0) {
      outCtrl = ReplayControlCmd{};
      outCtrl.seq         = seq;
      outCtrl.timestampUs = tsUs;
      strncpy(outCtrl.cmd, tok[3], sizeof(outCtrl.cmd) - 1);
      if (nt >= 5) strncpy(outCtrl.arg1, tok[4], sizeof(outCtrl.arg1) - 1);
      if (nt >= 6) strncpy(outCtrl.arg2, tok[5], sizeof(outCtrl.arg2) - 1);
      return ReplayMsgType::CTRL;
    }

    sendErr(errOut, seq, tsUs, "FMT");
    return ReplayMsgType::NONE;
  }

  char     lineBuf_[LINE_CAP];
  size_t   lineLen_;
  bool     overflow_;
  uint32_t rxOk_;
  uint32_t rxErr_;
};
