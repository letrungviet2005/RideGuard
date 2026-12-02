#pragma once
#include <Arduino.h>
#include <SPI.h>
#include <stdint.h>

// =============================================================================
// Direct SPI.h ST7789 240x240 RGB565 Driver (Hardware-Verified Configuration)
//
// Verified wiring & bus parameters:
//   SCK = GPIO18, MOSI = GPIO23, RST = GPIO2, DC = GPIO15, NO CS
//   SPI_MODE3, 10 MHz, MSBFIRST, 240x240, RGB565, MADCTL = 0x00 (no offset)
// =============================================================================

class St7789Direct {
public:
  static constexpr int16_t  WIDTH      = 240;
  static constexpr int16_t  HEIGHT     = 240;
  static constexpr uint32_t SPI_HZ     = 10000000UL; // 10 MHz verified stable without CS

  St7789Direct(int8_t sclkPin, int8_t mosiPin, int8_t rstPin, int8_t dcPin)
      : sclk_(sclkPin), mosi_(mosiPin), rst_(rstPin), dc_(dcPin),
        settings_(SPI_HZ, MSBFIRST, SPI_MODE3) {}

  void begin() {
    pinMode(dc_, OUTPUT);
    digitalWrite(dc_, HIGH);

    // 1. Hardware reset
    if (rst_ >= 0) {
      pinMode(rst_, OUTPUT);
      digitalWrite(rst_, HIGH);
      delay(20);
      digitalWrite(rst_, LOW);
      delay(50);
      digitalWrite(rst_, HIGH);
      delay(150);
    }

    // 2. SPI bus init (VSPI: SCK=18, MISO=-1, MOSI=23, SS=-1)
    SPI.begin(sclk_, -1, mosi_, -1);

    // 3. Verified ST7789 initialization sequence
    writeCommand(0x01);           // SWRESET: Software reset
    delay(150);

    writeCommand(0x11);           // SLPOUT: Sleep out
    delay(120);

    writeCommand(0x3A);           // COLMOD: Interface Pixel Format
    writeData8(0x55);             // 16-bit RGB565
    delay(10);

    writeCommand(0x36);           // MADCTL: Memory Data Access Control
    writeData8(0x00);             // Top-to-bottom, left-to-right, RGB, zero offset
    delay(10);

    writeCommand(0x21);           // INVON: Display inversion on
    delay(10);

    writeCommand(0x13);           // NORON: Normal display mode on
    delay(10);

    writeCommand(0x29);           // DISPON: Display on
    delay(100);
  }

  void fillScreen(uint16_t color) {
    fillRect(0, 0, WIDTH, HEIGHT, color);
  }

  void fillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t color) {
    if (w <= 0 || h <= 0) return;
    if (x >= WIDTH || y >= HEIGHT) return;
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > WIDTH)  w = WIDTH - x;
    if (y + h > HEIGHT) h = HEIGHT - y;
    if (w <= 0 || h <= 0) return;

    uint16_t beColor = (uint16_t)((color >> 8) | (color << 8));
    for (int16_t i = 0; i < w; ++i) {
      lineBuf_[i] = beColor;
    }

    SPI.beginTransaction(settings_);
    setAddrWindowLocked((uint16_t)x, (uint16_t)y, (uint16_t)(x + w - 1), (uint16_t)(y + h - 1));
    digitalWrite(dc_, HIGH);
    for (int16_t row = 0; row < h; ++row) {
      SPI.writeBytes((const uint8_t*)lineBuf_, (uint32_t)w * 2u);
    }
    SPI.endTransaction();
  }

  void drawFastHLine(int16_t x, int16_t y, int16_t w, uint16_t color) {
    if (y < 0 || y >= HEIGHT || w <= 0) return;
    fillRect(x, y, w, 1, color);
  }

  // Scanline filled triangle (identical visual output to Adafruit_GFX::fillTriangle)
  void fillTriangle(int16_t x0, int16_t y0, int16_t x1, int16_t y1,
                    int16_t x2, int16_t y2, uint16_t color) {
    int16_t a, b, y, last;
    if (y0 > y1) { swap16(y0, y1); swap16(x0, x1); }
    if (y1 > y2) { swap16(y2, y1); swap16(x2, x1); }
    if (y0 > y1) { swap16(y0, y1); swap16(x0, x1); }

    if (y0 == y2) {
      a = b = x0;
      if (x1 < a) a = x1; else if (x1 > b) b = x1;
      if (x2 < a) a = x2; else if (x2 > b) b = x2;
      drawFastHLine(a, y0, b - a + 1, color);
      return;
    }

    int16_t dx01 = x1 - x0, dy01 = y1 - y0;
    int16_t dx02 = x2 - x0, dy02 = y2 - y0;
    int16_t dx12 = x2 - x1, dy12 = y2 - y1;
    int32_t sa = 0, sb = 0;

    last = (y1 == y2) ? y1 : (y1 - 1);

    for (y = y0; y <= last; ++y) {
      a = x0 + sa / dy01;
      b = x0 + sb / dy02;
      sa += dx01;
      sb += dx02;
      if (a > b) swap16(a, b);
      drawFastHLine(a, y, b - a + 1, color);
    }

    sa = (int32_t)dx12 * (y - y1);
    sb = (int32_t)dx02 * (y - y0);
    for (; y <= y2; ++y) {
      a = x1 + sa / dy12;
      b = x0 + sb / dy02;
      sa += dx12;
      sb += dx02;
      if (a > b) swap16(a, b);
      drawFastHLine(a, y, b - a + 1, color);
    }
  }

private:
  static inline void swap16(int16_t& a, int16_t& b) {
    int16_t t = a; a = b; b = t;
  }

  void writeCommand(uint8_t cmd) {
    SPI.beginTransaction(settings_);
    digitalWrite(dc_, LOW);
    SPI.transfer(cmd);
    SPI.endTransaction();
  }

  void writeData8(uint8_t data) {
    SPI.beginTransaction(settings_);
    digitalWrite(dc_, HIGH);
    SPI.transfer(data);
    SPI.endTransaction();
  }

  void setAddrWindowLocked(uint16_t x0, uint16_t y0, uint16_t x1, uint16_t y1) {
    digitalWrite(dc_, LOW);
    SPI.transfer(0x2A); // CASET
    digitalWrite(dc_, HIGH);
    uint8_t col[4] = {
      (uint8_t)(x0 >> 8), (uint8_t)(x0 & 0xFF),
      (uint8_t)(x1 >> 8), (uint8_t)(x1 & 0xFF)
    };
    SPI.writeBytes(col, 4);

    digitalWrite(dc_, LOW);
    SPI.transfer(0x2B); // RASET
    digitalWrite(dc_, HIGH);
    uint8_t row[4] = {
      (uint8_t)(y0 >> 8), (uint8_t)(y0 & 0xFF),
      (uint8_t)(y1 >> 8), (uint8_t)(y1 & 0xFF)
    };
    SPI.writeBytes(row, 4);

    digitalWrite(dc_, LOW);
    SPI.transfer(0x2C); // RAMWR
  }

  int8_t      sclk_;
  int8_t      mosi_;
  int8_t      rst_;
  int8_t      dc_;
  SPISettings settings_;
  uint16_t    lineBuf_[WIDTH];
};
