#include "ld2417_protocol.hpp"

#include <string.h>

namespace ld2417 {
namespace {

constexpr uint8_t HEADER_0 = 0xAA;
constexpr uint8_t HEADER_1 = 0xAA;
constexpr uint8_t TAIL_0 = 0x55;
constexpr uint8_t TAIL_1 = 0x55;

// Protocol bounds shared with the desktop simulator.
constexpr float Y_MIN_M = 0.001f;
constexpr float Y_MAX_M = 150.0f;
constexpr float ANGLE_MIN_DEG = -80.0f;
constexpr float ANGLE_MAX_DEG = 80.0f;

uint16_t readU16(const uint8_t* data) {
    return static_cast<uint16_t>(data[0] | (static_cast<uint16_t>(data[1]) << 8));
}

int16_t readI16(const uint8_t* data) {
    return static_cast<int16_t>(readU16(data));
}

}  // namespace

bool Decoder::decodeAt(const uint8_t* frame, size_t size, Frame& out) const {
    if (size < HEADER_BYTES + 1 + TAIL_BYTES) {
        return false;
    }
    if (frame[0] != HEADER_0 || frame[1] != HEADER_1) {
        return false;
    }
    if (frame[size - 2] != TAIL_0 || frame[size - 1] != TAIL_1) {
        return false;
    }
    const uint8_t count = frame[HEADER_BYTES];
    if (count == 0 || count > MAX_TARGETS) {
        return false;
    }
    const size_t expected = HEADER_BYTES + 1 + static_cast<size_t>(count) * TARGET_BYTES + TAIL_BYTES;
    if (size != expected) {
        return false;
    }

    Frame decoded;
    decoded.count = count;
    for (uint8_t index = 0; index < count; ++index) {
        const uint8_t* raw = frame + HEADER_BYTES + 1 + static_cast<size_t>(index) * TARGET_BYTES;
        Target& target = decoded.targets[index];
        target.id = raw[0];
        target.dir = raw[1];
        if (target.dir != DIR_LEFT && target.dir != DIR_RIGHT) {
            return false;
        }
        const float y_m = readU16(raw + 2) / 100.0f;
        const float v_kmh = readU16(raw + 4) / 100.0f;
        const uint16_t state = readU16(raw + 6);
        const int16_t angle = readI16(raw + 8);
        if (y_m < Y_MIN_M || y_m > Y_MAX_M) {
            return false;
        }
        if (angle < ANGLE_MIN_DEG || angle > ANGLE_MAX_DEG) {
            return false;
        }
        target.y_m = y_m;
        target.v_kmh = v_kmh;
        target.high_speed = (state & 0x0001) != 0;
        target.associated = ((state >> 1) & 0x0001) != 0;
        target.duration_frames = static_cast<uint8_t>((state >> 8) & 0xFF);
        target.angle_deg = angle;
    }
    out = decoded;
    return true;
}

size_t Decoder::feed(const uint8_t* data, size_t length, Frame* out, size_t capacity) {
    if (!data || !out || capacity == 0) {
        return 0;
    }
    size_t produced = 0;
    size_t index = 0;
    while (index < length) {
        // Append one byte, then try to decode a frame from the buffer.
        if (length_ < sizeof(buffer_)) {
            buffer_[length_++] = data[index++];
        } else {
            // The buffer is full but no frame matched; drop the oldest byte
            // and resynchronise on the next header.
            memmove(buffer_, buffer_ + 1, length_ - 1);
            length_--;
            continue;
        }

        // Wait until at least a header and a target count are available.
        if (length_ < HEADER_BYTES + 1) {
            continue;
        }
        if (buffer_[0] != HEADER_0 || buffer_[1] != HEADER_1) {
            // Not a header: drop the first byte and try again.
            memmove(buffer_, buffer_ + 1, length_ - 1);
            length_--;
            continue;
        }
        const uint8_t count = buffer_[HEADER_BYTES];
        if (count == 0 || count > MAX_TARGETS) {
            memmove(buffer_, buffer_ + 1, length_ - 1);
            length_--;
            continue;
        }
        const size_t expected = HEADER_BYTES + 1 + static_cast<size_t>(count) * TARGET_BYTES + TAIL_BYTES;
        if (length_ < expected) {
            continue;
        }
        Frame frame;
        if (decodeAt(buffer_, expected, frame)) {
            if (produced < capacity) {
                out[produced++] = frame;
            } else {
                // The caller's buffer was too small: count the frame instead
                // of dropping it silently.
                ++dropped_;
            }
            memmove(buffer_, buffer_ + expected, length_ - expected);
            length_ -= expected;
        } else {
            // Corrupt frame: drop the header and resynchronise.
            memmove(buffer_, buffer_ + 1, length_ - 1);
            length_--;
        }
    }
    return produced;
}

}  // namespace ld2417
