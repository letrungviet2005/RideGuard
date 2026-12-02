#pragma once
#include <Arduino.h>
#include <Wire.h>
#include <stdint.h>

// BMI160 register map (Bosch Sensortec BST-BMI160-DS000, revision 1.0).
//
// Only the registers this logger needs are named here.  Every value is taken
// from the datasheet register map; nothing is guessed.
namespace bmi160 {
    // Section 2.11.1 -- chip identity.
    constexpr uint8_t REG_CHIP_ID = 0x00;
    constexpr uint8_t CHIP_ID_VALUE = 0xD1;

    // Section 2.11.4 -- data registers.  Gyro starts at 0x0C, accelerometer
    // at 0x12; each axis is 16 bit little endian (low byte first).
    constexpr uint8_t REG_GYRO_DATA = 0x0C;
    constexpr uint8_t REG_ACCEL_DATA = 0x12;
    constexpr uint8_t REG_TEMPERATURE = 0x20;

    // Section 2.11.11 / 2.11.13 -- output data rate and bandwidth.
    // acc_odr/gyr_odr = 0b1000 selects 100 Hz; bwp = 0b010 selects the
    // normal (single stage) filter.  0x28 = (0b010 << 4) | 0b1000.
    constexpr uint8_t REG_ACC_CONF = 0x40;
    constexpr uint8_t REG_GYR_CONF = 0x42;
    constexpr uint8_t CONF_100HZ_NORMAL_FILTER = 0x28;

    // Section 2.11.12 / 2.11.14 -- full scale range.
    // acc_range = 0b0011 -> +/-2 g; gyr_range = 0b0000 -> +/-2000 deg/s.
    constexpr uint8_t REG_ACC_RANGE = 0x41;
    constexpr uint8_t REG_GYR_RANGE = 0x43;
    constexpr uint8_t ACC_RANGE_2G = 0x03;
    constexpr uint8_t GYR_RANGE_2000DPS = 0x00;

    // Section 2.11.35 -- command register.
    constexpr uint8_t REG_CMD = 0x7E;
    constexpr uint8_t CMD_ACCEL_NORMAL = 0x11;
    constexpr uint8_t CMD_GYRO_NORMAL = 0x15;
    constexpr uint8_t CMD_SOFT_RESET = 0xB6;

    // Section 3.2 -- sensitivities (typ. values from Table 2 and Table 3).
    // The accelerometer is configured for +/-2 g, so 16384 LSB/g.
    // The gyroscope is configured for +/-2000 deg/s, so 16.4 LSB/(deg/s).
    constexpr float ACCEL_LSB_PER_G = 16384.0f;
    constexpr float GYRO_LSB_PER_DPS = 16.4f;

    // Section 2.11.20 -- temperature: 0.002 K/LSB with a 23 deg C offset.
    constexpr float TEMP_LSB_K = 0.002f;
    constexpr float TEMP_OFFSET_C = 23.0f;

    constexpr uint8_t I2C_ADDRESS = 0x68;
}  // namespace bmi160

// Thin BMI160 driver over the Arduino Wire library.
//
// The driver only reports what the sensor actually delivered.  If a read
// fails it returns false and leaves the output untouched; the caller then
// records a gap rather than reusing the previous sample.
class Bmi160 {
public:
    bool begin(TwoWire& wire, uint8_t address = bmi160::I2C_ADDRESS);

    // Reads accelerometer (g), gyroscope (deg/s) and die temperature (deg C).
    bool read(float& ax_g, float& ay_g, float& az_g,
              float& gx_dps, float& gy_dps, float& gz_dps,
              float& temperature_C);

    bool chipId(uint8_t& id) { return readRegister(bmi160::REG_CHIP_ID, id); }

    // True once begin() has confirmed the chip identity.
    bool ready() const { return ready_; }

private:
    bool writeRegister(uint8_t reg, uint8_t value);
    bool readRegister(uint8_t reg, uint8_t& value);
    bool readBlock(uint8_t reg, uint8_t* buffer, size_t length);
    bool powerOn();
    bool configure();

    TwoWire* wire_ = nullptr;
    uint8_t address_ = bmi160::I2C_ADDRESS;
    bool ready_ = false;
};
