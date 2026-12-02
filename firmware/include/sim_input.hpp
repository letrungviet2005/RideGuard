#pragma once
#include "sim_state.hpp"

namespace sim {
namespace detail {
// Reports the first offending field name so a rejected line can be diagnosed
// without guessing. Returns nullptr when every field is acceptable.
inline const char* firstBadNumber(JsonVariantConst doc, const char* const* keys, size_t count,
                                  double lo, double hi) {
    for (size_t i = 0; i < count; i++) {
        if (!number(doc[keys[i]], lo, hi)) return keys[i];
    }
    return nullptr;
}
}

inline const char* ingest(State& s, JsonDocument& doc) {
    if(!integer(doc["protocol_version"],1,1) || !doc["type"].is<const char*>() ||
       !doc["session_id"].is<const char*>() || !integer(doc["seq"],1,0x7fffffff) ||
       !integer(doc["t_ms"],0,0x7fffffff)) return "ENVELOPE";
    String id=doc["session_id"].as<String>();
    if(id.length()<1 || id.length()>40) return "SESSION_ID";
    for(auto c:id) if(!isalnum(c) && c!='-' && c!='_') return "SESSION_ID";
    String type=doc["type"].as<String>();
    uint32_t seq=doc["seq"], t=doc["t_ms"];
    if(type=="SESSION_START") {
        auto rule=doc["rules"];
        if(!number(rule["yaw_threshold_dps"],.2,30) || !number(rule["near_m"],1,100) ||
           !integer(rule["confirm_ms"],50,2000) || !integer(rule["hold_ms"],0,2000) ||
           !integer(rule["stale_ms"],100,2000)) return "RULES";
        if(id==s.session) return "NEW_SESSION_REQUIRED";
        s=State{}; s.session=id; s.active=true; s.lastWall=millis(); s.now=t;
        s.rules={rule["yaw_threshold_dps"],rule["near_m"],rule["confirm_ms"],rule["hold_ms"],rule["stale_ms"]};
        return nullptr;
    }
    if(!s.active || id!=s.session) return "SESSION_MISMATCH";
    if(type=="PAUSE" || type=="RESUME" || type=="SESSION_STOP") {
        // seq is per control type; independent of sensor streams.
        if(type=="SESSION_STOP") s.active=false;
        else if(type=="PAUSE") s.paused=true;
        else {
            s.paused=false; s.fault=false; s.imu.valid=false;
            s.radar[0].valid=s.radar[1].valid=false; s.motion=0; s.filteredYaw=0;
        }
        s.lastWall=millis(); return nullptr;
    }
    if(s.paused) return "PAUSED";
    if(type=="IMU") {
        static const char* const accel[]={"ax_mps2","ay_mps2","az_mps2"};
        static const char* const gyro[]={"gx_dps","gy_dps","gz_dps"};
        const char* bad=detail::firstBadNumber(doc,accel,3,-200,200);
        if(!bad) bad=detail::firstBadNumber(doc,gyro,3,-2000,2000);
        if(bad) { s.badField=bad; return "IMU_RANGE"; }
        if(!integer(doc["timestamp_ms"],t,t)) { s.badField="timestamp_ms"; return "IMU_TIMESTAMP"; }
        if(!newer(s.imu,seq,t)) return "ORDER";
        motionUpdate(s,doc["gz_dps"],t);
        s.imu={true,seq,t,millis()};
    } else if(type=="RADAR_FRAME") {
        String radar=doc["radar_id"]|"";
        if(radar!="LEFT" && radar!="RIGHT") return "RADAR_ID";
        int r=radar=="LEFT"?0:1;
        if(!newer(s.radar[r],seq,t)) return "ORDER";
        if(!doc["targets"].is<JsonArray>() || doc["targets"].size()>MAX_TARGETS) return "TARGET_COUNT";
        Radar next; next.valid=true; next.seq=seq; next.t=t; next.wall=millis();
        for(JsonObjectConst target:doc["targets"].as<JsonArrayConst>()) {
            // Each field has its own domain; report the first offender by name.
            const char* bad=nullptr;
            if(!integer(target["track_id"],0,255)) bad="track_id";
            else if(!integer(target["dir"],1,2)) bad="dir";
            else if(!integer(target["associated"],0,1)) bad="associated";
            else if(!integer(target["high_speed"],0,1)) bad="high_speed";
            else if(!integer(target["duration_frames"],0,255)) bad="duration_frames";
            else if(!number(target["y_m"],.001,150)) bad="y_m";
            else if(!number(target["v_kmh"],0,655.35)) bad="v_kmh";
            else if(!number(target["angle_deg"],-80,80)) bad="angle_deg";
            if(bad) { s.badField=bad; return "TARGET_RANGE"; }
            for(size_t i=0;i<next.count;i++) if(next.targets[i].id==target["track_id"].as<int>()) return "DUPLICATE_TRACK";
            next.targets[next.count++]={target["track_id"],target["dir"],target["associated"],target["duration_frames"],
                                       target["y_m"],target["angle_deg"],target["v_kmh"]};
        }
        s.radar[r]=next;
    } else return "TYPE";
    s.now=max(s.now,t); s.lastWall=millis();
    return nullptr;
}
}
