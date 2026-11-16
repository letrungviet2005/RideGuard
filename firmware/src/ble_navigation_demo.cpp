#include <Arduino.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLE2902.h>
#include "navigation_wire.hpp"

using namespace rideguard::nav;
BLECharacteristic* outgoing;
// Protect state shared between Arduino loop and the BLE task.
SemaphoreHandle_t stateMutex;
Instruction latest;
uint32_t receivedAt = 0;
bool available = false;
volatile bool advertiseAgain = false;

class ServerCallbacks : public BLEServerCallbacks {
    void onConnect(BLEServer*) override {
        xSemaphoreTake(stateMutex, portMAX_DELAY);
        latest = {}; available = false;
        xSemaphoreGive(stateMutex);
        Serial.println("[BLE] connected; navigation session reset");
    }
    void onDisconnect(BLEServer*) override {
        xSemaphoreTake(stateMutex, portMAX_DELAY);
        latest = {}; available = false;
        xSemaphoreGive(stateMutex);
        advertiseAgain = true;
        Serial.println("[BLE] disconnected; navigation unavailable");
    }
};
class ReceiveCallbacks : public BLECharacteristicCallbacks {
    void onWrite(BLECharacteristic* characteristic) override {
        Instruction n;
        bool valid = decode(characteristic->getValue(), n);
        const char* error = "FMT";
        xSemaphoreTake(stateMutex, portMAX_DELAY);
        if (valid && (n.seq < latest.seq || (n.seq == latest.seq &&
                (n.maneuver != latest.maneuver || n.meters != latest.meters)))) {
            valid = false; error = "SEQ";
        }
        if (valid) {
            latest = n; receivedAt = millis(); available = n.maneuver != 'X';
            Serial.printf("[NAV RX] seq=%u maneuver=%s distance_m=%lu\n",n.seq,name(n.maneuver),(unsigned long)n.meters);
        }
        xSemaphoreGive(stateMutex);
        std::string response = valid ? "A," + std::to_string(n.seq)
            : "E," + std::to_string(n.seq) + "," + error;
        if (!valid) Serial.printf("[NAV ERROR] seq=%u reason=%s\n",n.seq,error);
        // A notification is only receipt/parse acknowledgement, never a hardware/apply ACK.
        outgoing->setValue(response); outgoing->notify();
        Serial.printf("[NAV TX] %s\n",response.c_str());
    }
};
void setup() {
    Serial.begin(115200);
    stateMutex = xSemaphoreCreateMutex();
    if (!stateMutex || !selfTest()) { Serial.println("[NAV SELFTEST] FAIL; BLE not started"); while(true) delay(1000); }
    Serial.println("[NAV SELFTEST] PASS 14 parser vectors");
    char deviceName[24];
    snprintf(deviceName,sizeof(deviceName),"RideGuard-%04X",(unsigned)(ESP.getEfuseMac() & 0xffff));
    BLEDevice::init(deviceName);
    auto server = BLEDevice::createServer();
    server->setCallbacks(new ServerCallbacks());
    auto svc = server->createService(service);
    outgoing = svc->createCharacteristic(tx,BLECharacteristic::PROPERTY_NOTIFY);
    outgoing->addDescriptor(new BLE2902());
    svc->createCharacteristic(rx,BLECharacteristic::PROPERTY_WRITE)->setCallbacks(new ReceiveCallbacks());
    svc->start();
    auto advertising = BLEDevice::getAdvertising();
    advertising->addServiceUUID(service);
    advertising->setScanResponse(true);
    advertising->start();
    Serial.printf("[BLE] advertising name=%s service=%s\n",deviceName,service);
    Serial.println("[NAV] demo only; no HUD/radar/IMU/rung; TTL=10000ms; no pairing security");
}
void loop() {
    if (advertiseAgain) { advertiseAgain = false; BLEDevice::startAdvertising(); Serial.println("[BLE] advertising restarted"); }
    xSemaphoreTake(stateMutex, portMAX_DELAY);
    if (available && (uint32_t)(millis()-receivedAt) >= 10000) {
        available = false; Serial.println("[NAV] expired; navigation unavailable");
    }
    xSemaphoreGive(stateMutex);
    delay(10);
}
