#pragma once
#include "sim_state.hpp"

namespace sim {
inline void result(State& s, JsonDocument& doc) {
    const uint32_t wall=millis();
    doc.clear();
    doc["protocol_version"]=1; doc["type"]="RESULT";
    doc["session_id"]=s.session; doc["seq"]=++s.outputSeq; doc["t_ms"]=s.now;
    doc["paused"]=s.paused;
    const char* unknown=!s.active ? "NO_SESSION" : s.fault ? "INVALID_INPUT" :
        wall-s.lastWall>=1000 ? "LINK_STALE" : !fresh(s,s.imu,wall) ? "IMU_STALE" :
        (!fresh(s,s.radar[0],wall)||!fresh(s,s.radar[1],wall)) ? "RADAR_STALE" : nullptr;
    if (s.paused) unknown="PAUSED";
    doc["motion"]=unknown ? "UNKNOWN" : s.motion==1 ? "LEFT" : s.motion==-1 ? "RIGHT" : "STRAIGHT";
    doc["filtered_yaw_dps"]=s.filteredYaw;
    // Integrated yaw: the heading offset from straight ahead.  The rate
    // changes sign halfway through a lane change, this angle does not.
    doc["heading_deg"]=s.headingDeg;
    auto ages=doc.createNestedObject("sensors");
    for(int i=0;i<3;i++) {
        const Sensor& sensor=i==0 ? s.imu : static_cast<const Sensor&>(s.radar[i-1]);
        auto a=ages.createNestedObject(i==0 ? "IMU" : i==1 ? "LEFT" : "RIGHT");
        a["valid"]=fresh(s,sensor,wall); a["seq"]=sensor.seq; a["t_ms"]=sensor.t;
        if(sensor.valid) { a["sim_age_ms"]=s.now-sensor.t; a["wall_age_ms"]=wall-sensor.wall; }
        else { a["sim_age_ms"]=nullptr; a["wall_age_ms"]=nullptr; }
    }
    bool seen[2]={false,false}, high[2]={false,false};
    int cause[2]={-1,-1};
    const char* causeRadar[2]={"",""};
    // Heading offset from straight ahead, in degrees.  Positive means the
    // vehicle is angled to the left, negative to the right.
    const float heading=s.headingDeg;
    auto all=doc.createNestedArray("targets");
    for(int r=0;r<2;r++) {
        if(!fresh(s,s.radar[r],wall)) continue;
        for(size_t n=0;n<s.radar[r].count;n++) {
            const Target& target=s.radar[r].targets[n];
            // Mount x=.65, y=+/-.4, yaw=pi. Local lateral is rightward.
            float bodyY=(r==0 ? .4f : -.4f)-target.y*tanf(target.angle*PI/180);
            int side=bodyY>=0 ? 0 : 1;
            seen[side]=true;
            if(cause[side]<0) { cause[side]=target.id; causeRadar[side]=r==0?"LEFT":"RIGHT"; }
            // Unsigned vendor speed is NOT interpreted as signed closing speed.
            // Experimental rule: near target + sustained yaw towards its side.
            //
            // The yaw *rate* alone is not enough.  A lane change turns left
            // and then steers back to straight; in the second half the rate
            // points right while the vehicle is still angled left.  Warning
            // there would flag a vehicle that is merely straightening up, so
            // the rate must agree with the heading offset: the vehicle has to
            // actually be angled towards the side it is warning about.
            bool turningTowards = s.motion==(side==0?1:-1);
            bool angledTowards  = side==0 ? heading>0 : heading<0;
            bool danger=target.y<=s.rules.near && turningTowards && angledTowards;
            if(danger) { high[side]=true; cause[side]=target.id; causeRadar[side]=r==0?"LEFT":"RIGHT"; }
            auto t=all.createNestedObject();
            t["radar_id"]=r==0?"LEFT":"RIGHT"; t["track_id"]=target.id;
            t["y_m"]=target.y; t["angle_deg"]=target.angle; t["associated"]=target.associated;
            t["duration_frames"]=target.duration; t["side"]=side==0?"LEFT":"RIGHT";
        }
    }
    for(int side=0;side<2;side++) {
        auto light=doc.createNestedObject(side==0?"left":"right");
        if(unknown) {
            light["level"]="UNKNOWN"; light["reason_code"]=unknown; s.highUntil[side]=0;
        } else {
            if(high[side]) s.highUntil[side]=s.now+s.rules.hold;
            bool held=seen[side] && s.now<s.highUntil[side];
            light["level"]=held?"HIGH":seen[side]?"MONITOR":"NONE";
            light["reason_code"]=held?"TURN_TOWARD_NEAR_TARGET":seen[side]?"TARGET_IN_ZONE":"EMPTY_VALID_FRAMES";
        }
        light["track_id"]=cause[side]; light["radar_id"]=causeRadar[side];
    }
}
}
