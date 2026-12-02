#pragma once
#include <Arduino.h>
#include <ArduinoJson.h>
#include <cmath>

namespace sim {
constexpr size_t MAX_TARGETS = 4;
struct Target { int id=0, dir=0, associated=0, duration=0; float y=0, angle=0, speed=0; };
struct Sensor {
    bool valid=false;
    uint32_t seq=0, t=0, wall=0;
};
struct Radar : Sensor { Target targets[MAX_TARGETS]; size_t count=0; };
struct Rules { float yaw=2, near=18; uint32_t confirm=200, hold=350, stale=260; };
struct State {
    String session;
    bool active=false, paused=false, fault=false;
    uint32_t now=0, lastWall=0, outputSeq=0, lastControl=0;
    Sensor imu;
    Radar radar[2];
    Rules rules;
    float filteredYaw=0;
    // Integrated yaw, i.e. the heading offset from straight ahead in degrees.
    // The yaw *rate* changes sign halfway through a lane change: the second
    // half is the vehicle steering back to straight, not a turn towards the
    // other side.  The integrated angle tells the two apart.
    float headingDeg=0;
    int candidate=0, motion=0;
    uint32_t candidateSince=0, highUntil[2]={0,0};
    // Name of the field that caused the last rejection, for diagnostics.
    const char* badField=nullptr;
};
inline bool number(JsonVariantConst v, double lo, double hi) {
    return v.is<double>() && std::isfinite(v.as<double>()) && v.as<double>()>=lo && v.as<double>()<=hi;
}
inline bool integer(JsonVariantConst v, uint32_t lo, uint32_t hi) {
    return v.is<uint32_t>() && v.as<uint32_t>()>=lo && v.as<uint32_t>()<=hi;
}
inline bool fresh(const State& s, const Sensor& sensor, uint32_t wall) {
    return sensor.valid && s.now>=sensor.t && s.now-sensor.t<=s.rules.stale && wall-sensor.wall<1000;
}
inline bool newer(const Sensor& sensor, uint32_t seq, uint32_t t) {
    return seq>sensor.seq && (!sensor.valid || t>sensor.t);
}
inline void motionUpdate(State& s, float yaw, uint32_t t) {
    float dt=s.imu.valid ? (t-s.imu.t)/1000.f : .01f;
    if (dt>.2f) { s.filteredYaw=0; s.candidate=0; s.motion=0; s.headingDeg=0; }
    s.filteredYaw += (dt/(.08f+dt))*(yaw-s.filteredYaw);
    // Integrate the filtered rate into a heading offset.  A lane change turns
    // left first and steers back to straight afterwards; only the first half
    // has the rate pointing at the new lane, the second half has it pointing
    // back.  The integrated angle keeps the sign of the *offset* throughout.
    s.headingDeg += s.filteredYaw*dt;
    int candidate=s.filteredYaw>s.rules.yaw ? 1 : s.filteredYaw<-s.rules.yaw ? -1 : 0;
    if (candidate!=s.candidate) { s.candidate=candidate; s.candidateSince=t; }
    s.motion=(t-s.candidateSince>=s.rules.confirm) ? candidate : 0;
}
}
