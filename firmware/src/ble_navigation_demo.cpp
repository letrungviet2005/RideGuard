#include <Arduino.h>
#include "navigation_service.hpp"
void setup() { Serial.begin(115200); navigationSetup(); }
void loop() { navigationTick(); delay(10); }
