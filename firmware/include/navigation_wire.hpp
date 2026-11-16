#pragma once
#include <cstdint>
#include <string>

namespace rideguard::nav {
constexpr const char* service = "b7631000-4c6f-4a90-9f78-36ebfc170001";
constexpr const char* rx = "b7631001-4c6f-4a90-9f78-36ebfc170001";
constexpr const char* tx = "b7631002-4c6f-4a90-9f78-36ebfc170001";
struct Instruction { uint16_t seq = 0; char maneuver = 'X'; uint32_t meters = 0; };
inline bool number(const std::string& s, uint32_t max, uint32_t& out) {
    if (s.empty() || (s.size() > 1 && s[0] == '0')) return false;
    out = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        out = out * 10 + (c - '0');
        if (out > max) return false;
    }
    return true;
}
// One ATT write = one frame, ASCII, max 20 bytes. seq=0 reserved for unparseable errors.
inline bool decode(const std::string& s, Instruction& n) {
    n = {};
    if (s.size() > 20 || s.size() < 7 || s.substr(0,2) != "N,") return false;
    auto a = s.find(',',2);
    uint32_t seq;
    if (a == std::string::npos || !number(s.substr(2,a-2),65535,seq) || seq == 0) return false;
    n.seq = seq;
    if (a + 3 >= s.size() || s[a+2] != ',') return false;
    n.maneuver = s[a+1];
    if (n.maneuver != 'L' && n.maneuver != 'R' && n.maneuver != 'S' && n.maneuver != 'X') return false;
    if (!number(s.substr(a+3),99999,n.meters)) return false;
    return n.maneuver != 'X' || n.meters == 0;
}
inline const char* name(char c) {
    return c == 'L' ? "LEFT" : c == 'R' ? "RIGHT" : c == 'S' ? "STRAIGHT" : "END";
}
inline bool selfTest() {
    Instruction n;
    return decode("N,42,L,50",n) && n.seq==42 && n.maneuver=='L' && n.meters==50
        && decode("N,65535,R,99999",n) && decode("N,44,S,300",n) && decode("N,45,X,0",n)
        && !decode("N,0,L,50",n) && !decode("N,65536,L,50",n) && !decode("N,1,L,100000",n)
        && !decode("N,1,X,1",n) && !decode("N,1,Q,50",n) && !decode("N,1,L,-1",n)
        && !decode("N,01,L,50",n) && !decode("N,1,L,50\n",n)
        && !decode("N,1,L,1,2",n) && !decode(std::string(21,'A'),n);
}
}
