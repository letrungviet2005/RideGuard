// Host-side check for the LD2417 decoder.
//
// The firmware decoder and the Python decoder are two independent
// implementations of the same vendor protocol.  This program feeds the
// firmware decoder the same bytes the Python test uses and prints the
// decoded targets, so the two can be compared by eye or by diff.
//
// Build (from the repository root, with a C++17 compiler):
//   g++ -std=c++17 -I firmware/include firmware/src/drivers/ld2417_protocol.cpp \
//       firmware/tests/ld2417_host_check.cpp -o ld2417_host_check
//   ./ld2417_host_check
//
// The output format is one line per target:
//   id dir y_m v_kmh high associated duration angle
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "ld2417_protocol.hpp"

namespace {

// The official example frame from
// HLK-LD2417串口协议说明V1.0.4.pdf, identical to the fixture used by
// tools/rideguard-simulator/tests/test_ld2417.py.
const uint8_t OFFICIAL[] = {
    0xAA, 0xAA, 0x03,
    0x0D, 0x02, 0x6A, 0x02, 0xD7, 0x0B, 0x02, 0x0F, 0x23, 0x00,
    0x0E, 0x02, 0x80, 0x00, 0x2A, 0x07, 0x00, 0x0F, 0x11, 0x00, 0x1F,
    0x01, 0x1D, 0x02, 0x87, 0x1A, 0x01, 0x0B, 0xEE, 0xFF,
    0x55, 0x55,
};

// A frame with a negative angle, to exercise the signed conversion.
const uint8_t NEGATIVE_ANGLE[] = {
    0xAA, 0xAA, 0x01,
    0x0B, 0x01, 0x64, 0x00, 0x00, 0x00, 0x00, 0x00, 0xEE, 0xFF,
    0x55, 0x55,
};

void dump(const char* label, const uint8_t* data, size_t size) {
    ld2417::Decoder decoder;
    ld2417::Frame frames[4];
    const size_t count = decoder.feed(data, size, frames, 4);
    std::printf("%s frames=%zu dropped=%zu\n", label, count, decoder.dropped());
    for (size_t index = 0; index < count; ++index) {
        for (uint8_t target = 0; target < frames[index].count; ++target) {
            const ld2417::Target& item = frames[index].targets[target];
            std::printf("  id=%u dir=%u y=%.2f v=%.2f high=%d assoc=%d dur=%u angle=%d\n",
                        item.id, item.dir, item.y_m, item.v_kmh,
                        item.high_speed ? 1 : 0, item.associated ? 1 : 0,
                        item.duration_frames, item.angle_deg);
        }
    }
}

}  // namespace

int main() {
    dump("official", OFFICIAL, sizeof(OFFICIAL));
    dump("negative", NEGATIVE_ANGLE, sizeof(NEGATIVE_ANGLE));

    // Garbage in front of the frame must be skipped, not decoded.
    uint8_t noisy[sizeof(OFFICIAL) + 3];
    noisy[0] = 0x00;
    noisy[1] = 0xFF;
    noisy[2] = 0xAA;
    std::memcpy(noisy + 3, OFFICIAL, sizeof(OFFICIAL));
    dump("noisy", noisy, sizeof(noisy));
    return 0;
}
