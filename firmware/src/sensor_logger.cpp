/* RideGuard hardware logger — LD2417 radar + BMI160 IMU, synchronised.
 *
 * Purpose
 * -------
 * Record *real* sensor data so it can be replayed against the simulator and
 * compared with the simulated scenarios.  The desktop app expects a radar
 * CSV in the Hi-Link logger format and a BMI160 CSV with the
 * ``timestamp_us / ax_g / gx_dps / temperature_C`` schema, so this firmware
 * writes exactly those two schemas plus a shared clock.
 *
 * Synchronisation
 * ---------------
 * Both streams are timestamped from the **same** ESP32 ``micros()`` counter.
 * A single ``t_us`` column appears in both files, so the two recordings can
 * be joined without ever mixing the PC clock and the ESP32 clock:
 *
 *   * ``RADAR`` records  ->  ``ms`` column, relative to the first radar frame
 *   * ``IMU`` records    ->  ``timestamp_us`` column, relative to the same
 *                            origin
 *
 * The simulator treats the radar CSV as needing both radar streams to stay
 * fresh.  This board has **one** LD2417, so only one side is recorded and
 * the board correctly reports ``RADAR_STALE`` until a second radar is
 * added.  This logger never invents frames for the missing side.
 *
 * Hardware
 * --------
 *   LD2417  : UART1 (RX pin 16 by default), 115200 8N1.
 *   BMI160  : I2C, address 0x68 (0x69 if ADDR is tied high).
 *
 * Output
 * ------
 * A plain-text log on the USB serial port at ``LOG_BAUD``.  Every record is
 * one line; the desktop tool splits the stream by record type.
 */
#include <Arduino.h>

#include <cstdarg>
#include <cstdio>

#include "bmi160.hpp"
#include "ld2417_protocol.hpp"

namespace {

// ---------------------------------------------------------------- pin map --
constexpr int RADAR_RX_PIN = 17;   // LD2417 TXC -> ESP32 RX2 (GPIO17)
constexpr int RADAR_TX_PIN = 16;   // ESP32 TX2 (GPIO16) -> LD2417 RXC
constexpr int RADAR_BAUD = 115200; // LD2417 factory default
constexpr int LOG_BAUD = 921600;   // USB serial to the host

// ---------------------------------------------------------------- timing ----
// The LD2417 reports every 65 ms.  The IMU is configured for 100 Hz in the
// BMI160 driver.  The logger samples the IMU on its own cadence and the
// radar whenever bytes arrive; both carry the same clock.
constexpr uint32_t IMU_PERIOD_US = 10000;  // 100 Hz

// ---------------------------------------------------------------- log ----
constexpr size_t LOG_LINE_MAX = 256;

HardwareSerial& logPort() {
    // UART0 is the USB serial bridge on the ESP32-D0WD-V3 (CP210x).
    static HardwareSerial port(0);
    return port;
}

HardwareSerial& radarPort() {
    // UART2 is the only free UART on this board: UART0 carries the USB
    // bridge and UART1 is reserved for the future BLE/console use.
    // GPIO16 is TX2 and GPIO17 is RX2, which is why the radar's TXC has to
    // go to GPIO17 (RX2).
    static HardwareSerial port(2);
    return port;
}

Bmi160 imu;
ld2417::Decoder radarDecoder;

// Session timing.  ``baseUs`` is the common origin for both streams.
uint64_t baseUs = 0;
bool baseSet = false;

// Counters, reported at the end of the run so the operator can tell whether
// the capture was complete.
uint32_t radarFrames = 0;
uint32_t radarTargets = 0;
uint32_t radarDropped = 0;
uint32_t imuSamples = 0;
uint32_t imuErrors = 0;

void writeLog(const char* format, ...) __attribute__((format(printf, 1, 2)));

void writeLog(const char* format, ...) {
    char line[LOG_LINE_MAX];
    va_list args;
    va_start(args, format);
    const int written = vsnprintf(line, sizeof(line), format, args);
    va_end(args);
    if (written <= 0) {
        return;
    }
    size_t length = static_cast<size_t>(written);
    if (length >= sizeof(line)) {
        length = sizeof(line) - 1;
    }
    logPort().write(reinterpret_cast<const uint8_t*>(line), length);
    logPort().write('\n');
}

// ``micros()`` is a 32 bit counter on the ESP32 and wraps roughly every
// 71.6 minutes.  A long capture would then see the timestamps jump
// backwards, so the wrap is counted and the origin is kept consistent.
uint64_t nowUs() {
    static uint32_t last = 0;
    static uint64_t overflows = 0;
    const uint32_t now = micros();
    if (now < last) {
        ++overflows;
    }
    last = now;
    return (overflows << 32) | now;
}

uint64_t relativeUs(uint64_t absolute) {
    if (!baseSet) {
        baseUs = absolute;
        baseSet = true;
    }
    return absolute - baseUs;
}

void writeHeader() {
    writeLog("# RideGuard hardware logger v1");
    writeLog("# radar=LD2417 uart=%d imu=BMI160 i2c=0x68 imu_hz=100", RADAR_BAUD);
    writeLog("# RADAR rows: ms,frame,id,huong,y_m,v_kmh,goc,cao_toc,lien_ket,ton_tai");
    writeLog("# IMU rows:   timestamp_us,ax_g,ay_g,az_g,gx_dps,gy_dps,gz_dps,temperature_C");
    writeLog("# Both share one origin: the first timestamp written.");
}

void writeRadarFrame(const ld2417::Frame& frame) {
    // Every target of one frame carries the same timestamp.  Sampling the
    // clock per target would make the rows of a single frame drift by a few
    // microseconds, and the desktop parser rejects a radar stream whose
    // timestamps go backwards.
    const uint64_t stamp = relativeUs(nowUs());
    const uint32_t ms = static_cast<uint32_t>(stamp / 1000ULL);
    for (uint8_t index = 0; index < frame.count; ++index) {
        const ld2417::Target& target = frame.targets[index];
        writeLog("RADAR,%u,%u,%u,%s,%.2f,%.2f,%d,%u,%u,%u",
                 ms,
                 radarFrames,
                 target.id,
                 target.dir == ld2417::DIR_LEFT ? "trai" : "phai",
                 target.y_m,
                 target.v_kmh,
                 static_cast<int>(target.angle_deg),
                 target.high_speed ? 1u : 0u,
                 target.associated ? 1u : 0u,
                 target.duration_frames);
    }
    ++radarFrames;
    radarTargets += frame.count;
}

void writeImuSample(float ax_g, float ay_g, float az_g,
                    float gx_dps, float gy_dps, float gz_dps,
                    float temperature_C) {
    const uint64_t stamp = relativeUs(nowUs());
    writeLog("IMU,%llu,%.5f,%.5f,%.5f,%.4f,%.4f,%.4f,%.2f",
             static_cast<unsigned long long>(stamp),
             ax_g, ay_g, az_g, gx_dps, gy_dps, gz_dps, temperature_C);
    ++imuSamples;
}

void writeSummary() {
    writeLog("# summary radar_frames=%u radar_targets=%u radar_dropped=%u imu_samples=%u imu_errors=%u",
             radarFrames, radarTargets, radarDropped, imuSamples, imuErrors);
}

}  // namespace

void setup() {
    logPort().begin(LOG_BAUD);
    logPort().setTimeout(10);
    writeHeader();

    radarPort().begin(RADAR_BAUD, SERIAL_8N1, RADAR_RX_PIN, RADAR_TX_PIN);
    radarPort().setTimeout(10);

    // The origin is fixed here, before any sensor is read, so the radar and
    // the IMU share it no matter which one happens to deliver first.
    baseUs = nowUs();
    baseSet = true;

    const bool imuOk = imu.begin(Wire);
    writeLog("# BMI160 %s", imuOk ? "ready" : "NOT FOUND (check wiring and I2C address)");
    if (imuOk) {
        uint8_t id = 0;
        imu.chipId(id);
        writeLog("# BMI160 chip_id=0x%02X range=+/-2g gyro=+/-2000dps odr=100Hz", id);
    }
    writeLog("# READY");
}

void loop() {
    // --- radar ---------------------------------------------------------
    static uint8_t rx[256];
    const int available = radarPort().available();
    if (available > 0) {
        // Read only what is already buffered.  ``readBytes`` with a fixed
        // length would block until that many bytes arrive, which would stall
        // the loop and drop IMU samples.
        const int wanted = available < static_cast<int>(sizeof(rx)) ? available
                                                                     : static_cast<int>(sizeof(rx));
        const int read = radarPort().readBytes(rx, static_cast<size_t>(wanted));
        if (read > 0) {
            ld2417::Frame frames[4];
            const size_t count = radarDecoder.feed(rx, static_cast<size_t>(read), frames, 4);
            for (size_t index = 0; index < count; ++index) {
                writeRadarFrame(frames[index]);
            }
            if (radarDecoder.dropped() > 0) {
                radarDropped += radarDecoder.dropped();
                writeLog("# WARNING: %u khung radar bị mất (bộ đệm đầy)",
                         static_cast<unsigned>(radarDecoder.dropped()));
                radarDecoder.reset();
            }
        }
    }

    // --- IMU -----------------------------------------------------------
    static uint32_t nextImuUs = 0;
    const uint64_t current = nowUs();
    if (nextImuUs == 0) {
        nextImuUs = static_cast<uint32_t>(current);
    }
    if (current >= nextImuUs && imu.ready()) {
        float ax_g, ay_g, az_g, gx_dps, gy_dps, gz_dps, temperature_C;
        if (imu.read(ax_g, ay_g, az_g, gx_dps, gy_dps, gz_dps, temperature_C)) {
            writeImuSample(ax_g, ay_g, az_g, gx_dps, gy_dps, gz_dps, temperature_C);
        } else {
            ++imuErrors;
        }
        nextImuUs += IMU_PERIOD_US;
        // If the loop was delayed, resynchronise instead of bursting.
        if (nextImuUs + IMU_PERIOD_US < current) {
            nextImuUs = static_cast<uint32_t>(current) + IMU_PERIOD_US;
        }
    }

    // --- operator commands ---------------------------------------------
    while (logPort().available()) {
        const char command = static_cast<char>(logPort().read());
        switch (command) {
            case 's':
            case 'S':
                writeLog("SCENARIO,%llu,start",
                         static_cast<unsigned long long>(relativeUs(nowUs())));
                break;
            case 'e':
            case 'E':
                writeLog("SCENARIO,%llu,end",
                         static_cast<unsigned long long>(relativeUs(nowUs())));
                break;
            case 'x':
            case 'X':
                writeSummary();
                break;
            default:
                break;
        }
    }
}
