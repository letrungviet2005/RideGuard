#pragma once
#include <stddef.h>
#include <stdint.h>

// Hi-Link LD2417 UART telemetry decoder.
//
// Frame layout from the official "HLK-LD2417串口协议说明V1.0.4.pdf",
// section 1.  All multi-byte integers are little endian.
//
//   AA AA | N | target 1 .. target N | 55 55
//
// Each target is exactly 10 bytes:
//   id (u8) | dir (u8) | y_m (u16, /100 m) | v_kmh (u16, /100 km/h)
//           | state (u16) | angle (i16, degrees)
//
// state bit 0     = high-speed flag
// state bit 1     = associated-with-target flag
// state bits 8-15 = track duration in frames
//
// dir: 1 = left lane, 2 = right lane.
namespace ld2417 {

constexpr size_t HEADER_BYTES = 2;
constexpr size_t TAIL_BYTES = 2;
constexpr size_t TARGET_BYTES = 10;
constexpr size_t MAX_TARGETS = 4;
constexpr size_t MAX_FRAME_BYTES = HEADER_BYTES + 1 + MAX_TARGETS * TARGET_BYTES + TAIL_BYTES;

constexpr uint8_t DIR_LEFT = 1;
constexpr uint8_t DIR_RIGHT = 2;

struct Target {
    uint8_t id = 0;
    uint8_t dir = DIR_LEFT;
    float y_m = 0.0f;
    float v_kmh = 0.0f;
    bool high_speed = false;
    bool associated = false;
    uint8_t duration_frames = 0;
    int16_t angle_deg = 0;
};

struct Frame {
    Target targets[MAX_TARGETS];
    uint8_t count = 0;
};

// Incremental byte-stream decoder.  feed() returns the number of complete
// frames written into `out`; malformed frames are skipped rather than being
// turned into partial targets.
class Decoder {
public:
    // Appends bytes and decodes as many complete frames as possible.
    size_t feed(const uint8_t* data, size_t length, Frame* out, size_t capacity);

    // Frames that were decoded but could not be written because ``out`` was
    // full.  A non-zero value means data was lost and the caller should say
    // so rather than silently dropping it.
    size_t dropped() const { return dropped_; }

    void reset() { length_ = 0; dropped_ = 0; }

private:
    bool decodeAt(const uint8_t* frame, size_t size, Frame& out) const;

    uint8_t buffer_[MAX_FRAME_BYTES] = {};
    size_t length_ = 0;
    size_t dropped_ = 0;
};

}  // namespace ld2417
