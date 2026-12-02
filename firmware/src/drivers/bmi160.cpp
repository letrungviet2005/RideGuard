#include "bmi160.hpp"

namespace {
constexpr uint32_t I2C_CLOCK_HZ = 400000;
constexpr uint32_t RESET_SETTLE_MS = 20;
constexpr uint32_t POWER_ON_SETTLE_MS = 60;
constexpr uint32_t CONFIG_SETTLE_MS = 20;

// Section 2.11.20: temperature is reported as a 16 bit value where
// 0x0000 corresponds to 23 deg C and one LSB is 0.002 K.
int16_t decodeTemperature(uint16_t raw) {
    return static_cast<int16_t>(raw);
}
}  // namespace

bool Bmi160::begin(TwoWire& wire, uint8_t address) {
    wire_ = &wire;
    address_ = address;
    ready_ = false;

    wire_->begin();
    wire_->setClock(I2C_CLOCK_HZ);

    uint8_t id = 0;
    if (!chipId(id)) {
        return false;
    }
    if (id != bmi160::CHIP_ID_VALUE) {
        return false;
    }
    if (!powerOn() || !configure()) {
        return false;
    }
    ready_ = true;
    return true;
}

bool Bmi160::powerOn() {
    // A soft reset puts the chip into a known state.  Section 2.2: the
    // gyroscope needs up to 55 ms to reach normal mode after suspend.
    if (!writeRegister(bmi160::REG_CMD, bmi160::CMD_SOFT_RESET)) {
        return false;
    }
    delay(RESET_SETTLE_MS);
    if (!writeRegister(bmi160::REG_CMD, bmi160::CMD_GYRO_NORMAL)) {
        return false;
    }
    delay(POWER_ON_SETTLE_MS);
    if (!writeRegister(bmi160::REG_CMD, bmi160::CMD_ACCEL_NORMAL)) {
        return false;
    }
    delay(POWER_ON_SETTLE_MS);
    return true;
}

bool Bmi160::configure() {
    // Order matters: the ranges and the data rates must be programmed before
    // the sensors are put into normal mode, otherwise the first samples can be
    // scaled with the previous full-scale range.
    if (!writeRegister(bmi160::REG_ACC_RANGE, bmi160::ACC_RANGE_2G)) {
        return false;
    }
    if (!writeRegister(bmi160::REG_GYR_RANGE, bmi160::GYR_RANGE_2000DPS)) {
        return false;
    }
    if (!writeRegister(bmi160::REG_ACC_CONF, bmi160::CONF_100HZ_NORMAL_FILTER)) {
        return false;
    }
    if (!writeRegister(bmi160::REG_GYR_CONF, bmi160::CONF_100HZ_NORMAL_FILTER)) {
        return false;
    }
    delay(CONFIG_SETTLE_MS);
    return true;
}

bool Bmi160::writeRegister(uint8_t reg, uint8_t value) {
    if (!wire_) {
        return false;
    }
    wire_->beginTransmission(address_);
    wire_->write(reg);
    wire_->write(value);
    return wire_->endTransmission() == 0;
}

bool Bmi160::readRegister(uint8_t reg, uint8_t& value) {
    if (!wire_) {
        return false;
    }
    wire_->beginTransmission(address_);
    wire_->write(reg);
    if (wire_->endTransmission(false) != 0) {
        return false;
    }
    if (wire_->requestFrom(address_, static_cast<uint8_t>(1)) != 1) {
        return false;
    }
    value = wire_->read();
    return true;
}

bool Bmi160::readBlock(uint8_t reg, uint8_t* buffer, size_t length) {
    if (!wire_ || !buffer || length == 0) {
        return false;
    }
    wire_->beginTransmission(address_);
    wire_->write(reg);
    if (wire_->endTransmission(false) != 0) {
        return false;
    }
    const size_t received = wire_->requestFrom(address_, static_cast<uint8_t>(length));
    if (received != length) {
        return false;
    }
    for (size_t index = 0; index < length; ++index) {
        buffer[index] = wire_->read();
    }
    return true;
}

bool Bmi160::read(float& ax_g, float& ay_g, float& az_g,
                   float& gx_dps, float& gy_dps, float& gz_dps,
                   float& temperature_C) {
    if (!ready_) {
        return false;
    }
    uint8_t gyro[6];
    uint8_t accel[6];
    if (!readBlock(bmi160::REG_GYRO_DATA, gyro, sizeof(gyro))) {
        return false;
    }
    if (!readBlock(bmi160::REG_ACCEL_DATA, accel, sizeof(accel))) {
        return false;
    }
    uint8_t temp[2];
    if (!readBlock(bmi160::REG_TEMPERATURE, temp, sizeof(temp))) {
        return false;
    }

    const int16_t gx = static_cast<int16_t>(gyro[0] | (gyro[1] << 8));
    const int16_t gy = static_cast<int16_t>(gyro[2] | (gyro[3] << 8));
    const int16_t gz = static_cast<int16_t>(gyro[4] | (gyro[5] << 8));
    const int16_t ax = static_cast<int16_t>(accel[0] | (accel[1] << 8));
    const int16_t ay = static_cast<int16_t>(accel[2] | (accel[3] << 8));
    const int16_t az = static_cast<int16_t>(accel[4] | (accel[5] << 8));
    const uint16_t tempRaw = static_cast<uint16_t>(temp[0] | (temp[1] << 8));

    ax_g = ax / bmi160::ACCEL_LSB_PER_G;
    ay_g = ay / bmi160::ACCEL_LSB_PER_G;
    az_g = az / bmi160::ACCEL_LSB_PER_G;
    gx_dps = gx / bmi160::GYRO_LSB_PER_DPS;
    gy_dps = gy / bmi160::GYRO_LSB_PER_DPS;
    gz_dps = gz / bmi160::GYRO_LSB_PER_DPS;
    temperature_C = decodeTemperature(tempRaw) * bmi160::TEMP_LSB_K + bmi160::TEMP_OFFSET_C;
    return true;
}
