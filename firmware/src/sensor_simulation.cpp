#include <Arduino.h>
#include <ArduinoJson.h>
#include "navigation_service.hpp"
#include "sim_input.hpp"
#include "sim_rules.hpp"

static sim::State state;
static DynamicJsonDocument input(8192), output(8192);
static char line[4096];
static size_t used=0;
static bool overflow=false;
static bool desync=false;
static uint32_t lastOutput=0;
// Diagnostics use only the ESP32 micros() clock. No per-sample serial log.
static bool timingLegacy=false;
static uint32_t rxBytes=0, rxLines=0, parserErrors=0, parseMaxUs=0, previousWriteUs=0;
static uint32_t rxPeak=0, rxSliceMaxUs=0, emitAtUs=0;
static uint32_t streamStamp[3][4] = {}; // seq, sim t_ms, LF received_us, processed_us
static char encoded[4096];

static void emit(JsonDocument& doc) {
    uint32_t started=micros();
    if(timingLegacy) { serializeJson(doc,Serial); Serial.write('\n'); }
    else {
        // ArduinoJson's Print adapter writes tiny fragments to HardwareSerial.
        // Serialize once, then use one bounded UART write instead.
        size_t size=serializeJson(doc,encoded,sizeof(encoded)-1);
        if(size>=sizeof(encoded)-1) { state.fault=true; return; }
        encoded[size++]='\n';
        Serial.write(reinterpret_cast<const uint8_t*>(encoded),size);
    }
    previousWriteUs=micros()-started;
}
static void processLine(uint32_t receivedUs) {
    uint32_t started=micros();
    rxLines++;
    const char* error=overflow ? "LINE_TOO_LONG" : desync ? "RX_DESYNC" : nullptr;
    input.clear();
    if(!error && deserializeJson(input,line,used,DeserializationOption::NestingLimit(6))) error="JSON";
    if(!error) error=sim::ingest(state,input);
    String type=input["type"]|"";
    if(error) { state.fault=true; parserErrors++; }
    if(!error && type=="SESSION_START") {
        timingLegacy=input["timing_legacy"]|false;
        rxBytes=0; rxLines=0; parserErrors=0; parseMaxUs=0; rxPeak=0; rxSliceMaxUs=0;
        memset(streamStamp,0,sizeof(streamStamp));
    }
    if(!error && (type=="IMU" || type=="RADAR_FRAME")) {
        int stream=type=="IMU" ? 0 : strcmp(input["radar_id"]|"","LEFT")==0 ? 1 : 2;
        streamStamp[stream][0]=input["seq"];
        streamStamp[stream][1]=input["t_ms"];
        streamStamp[stream][2]=receivedUs;
        streamStamp[stream][3]=micros();
    }
    parseMaxUs=max(parseMaxUs,uint32_t(micros()-started));
    if(error || type=="SESSION_START" || type=="PAUSE" || type=="RESUME" || type=="SESSION_STOP") {
        output.clear(); output["protocol_version"]=1; output["type"]=error ? "ERROR":"ACK";
        output["session_id"]=input["session_id"]|""; output["seq"]=input["seq"]|0;
        output["command"]=type; output["t_ms"]=state.now;
        if(error) {
            output["reason_code"]=error;
            if(state.badField) output["field"]=state.badField;
        }
        emit(output);
    }
    state.badField=nullptr;
    used=0; overflow=false; desync=false;
}
void setup() {
    // Large RX buffer: the host streams IMU at 100 Hz plus two radar frames
    // per radar period. A small buffer overflows while a line is being
    // parsed, which silently drops bytes and desynchronises framing.
    Serial.setRxBufferSize(16384);
    Serial.begin(921600);
    navigationSetup(false); // Same BLE parser/ACK and TTL as standalone navigation demo.
}
void loop() {
    // Legacy mode is explicitly opt-in for the before/after timing experiment.
    // Normal mode yields after 2048 bytes or 2 ms, including parsing time.
    // A partial line remains intact until a later iteration receives its LF.
    uint32_t sliceStart=micros();
    size_t consumed=0;
    rxPeak=max(rxPeak,uint32_t(Serial.available()));
    while (Serial.available()) {
        if(!timingLegacy && (consumed>=2048 || uint32_t(micros()-sliceStart)>=2000)) break;
        uint8_t chunk[256];
        size_t count;
        if(timingLegacy) { chunk[0]=Serial.read(); count=1; }
        else count=Serial.read(chunk,min(size_t(Serial.available()),sizeof(chunk)));
        consumed+=count;rxBytes+=count;
        for(size_t i=0;i<count;i++) {
        char c=char(chunk[i]);
        if(c=='\n') processLine(micros());
        else if(used<sizeof(line)-1) {
            // A line must start with '{'. Anything else means bytes were lost
            // upstream, so the rest of the line cannot be trusted.
            if(used==0 && c!='{' && c!=' ') desync=true;
            line[used++]=c;
        }
        else overflow=true;
        }
    }
    rxSliceMaxUs=max(rxSliceMaxUs,uint32_t(micros()-sliceStart));
    navigationTick();
    if(millis()-lastOutput>=100) {
        lastOutput=millis(); sim::result(state,output);
        auto diag=output.createNestedObject("diag");
        emitAtUs=micros();
        diag["emit_us"]=emitAtUs;
        diag["write_us"]=previousWriteUs; // previous emit; current duration only known after write
        diag["parse_max_us"]=parseMaxUs;
        diag["rx_slice_max_us"]=rxSliceMaxUs;
        diag["rx_bytes"]=rxBytes; diag["rx_lines"]=rxLines;
        diag["parser_errors"]=parserErrors; diag["rx_peak"]=rxPeak;
        diag["legacy"]=timingLegacy;
        auto streams=diag.createNestedArray("streams");
        for(int i=0;i<3;i++) {
            auto stamp=streams.createNestedArray();
            for(int j=0;j<4;j++) stamp.add(streamStamp[i][j]);
        }
        emit(output);
    }
    delay(1);
}
