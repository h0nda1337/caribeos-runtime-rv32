// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include "caribe_session.h"

namespace caribe_preferences {
constexpr uint32 Open=0x4350464f,Apply=0x43504641,Applied=0x43504644;
constexpr uint32 Raise=0x43504652,Report=0x43504653;
constexpr int32 ReadRaise=3;
struct Settings {
    uint8 picture=1,raise=0,single=0,shadow=1;
    bool valid() const { return picture<=2 && raise<=1 && single<=1 && shadow<=1; }
    const char *file() const { return picture==1 ? "Curve.png" : picture==2 ? "Dark.png" : "None"; }
    void encode(char (&out)[5]) const {
        out[0]='0'+picture; out[1]='0'+raise; out[2]='0'+single; out[3]='0'+shadow; out[4]=0;
    }
    bool parse(const char *value) {
        if(!value || strlen(value)!=4) return false;
        picture=value[0]-'0'; raise=value[1]-'0'; single=value[2]-'0'; shadow=value[3]-'0';
        return valid();
    }
    bool read(const void *data,size_t bytes) {
        if(!data || bytes!=sizeof(*this)) return false;
        Settings value;
        memcpy(&value,data,bytes);
        if(!value.valid()) return false;
        *this=value;
        return true;
    }
    bool send(uint32 code) const {
        return valid() && !caribe_peer_send(caribe_session::listener(),code,this,sizeof(*this),200000,0,0);
    }
};
static_assert(sizeof(Settings)==4);
inline int picture(const char *name) {
    if(!strcmp(name,"None")) return 0;
    if(!strcmp(name,"Curve.png")) return 1;
    if(!strcmp(name,"Dark.png")) return 2;
    return -1;
}
}
