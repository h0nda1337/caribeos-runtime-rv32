// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_font_wire.h"
#include "caribe_label_wire.h"
#include <cassert>
#include <vector>

using Bytes = std::vector<uint8_t>;
void word(Bytes &b, int32_t v) {
    auto start = b.size(); b.resize(start+4); memcpy(b.data()+start, &v, 4);
}
Bytes packet(const std::vector<Bytes> &strings) {
    Bytes b;
    word(b, 7); word(b, 2); word(b, static_cast<int>(strings.size()));
    for (const auto &s : strings) { word(b, static_cast<int>(s.size())); b.insert(b.end(), s.begin(), s.end()); }
    return b;
}
bool parse(const Bytes &b, int reply=7) {
    caribe_width::Slice out[caribe_width::limit];
    int32_t font = -1, count = -1;
    if (!caribe_width::parse(b.data(), b.size(), reply, font, count, out)) return false;
    assert(font == 2 && count > 0 && count <= 32);
    for (int i=0; i<count; ++i) assert(reinterpret_cast<const uint8_t *>(out[i].text)+out[i].size <= b.data()+b.size());
    return true;
}
int main() {
    {
        // Unaligned second header after an odd-length UTF-8 span, then empty shortcut.
        Bytes packet;
        for(int v : {7,9,2,0,-1,3}) word(packet,v);
        packet.insert(packet.end(),{'A',0xc3,0xa9});
        word(packet,0);
        int32_t font=0, count=0;
        caribe_width::Slice rows[caribe_width::limit];
        caribe_width::Extent ext{};
        auto valid=[&](size_t n){return caribe_width::parse(packet.data(),n,7,font,count,rows,&ext);};
        assert(valid(packet.size()) && font==9 && count==2 && rows[0].size==3 && !rows[1].size);
        for(size_t n=0;n<packet.size();++n) assert(!valid(n));
        packet[12]=1; assert(!valid(packet.size())); packet[12]=0;
        packet[16]=0; assert(!valid(packet.size())); packet[16]=255;
        packet.push_back(0); assert(!valid(packet.size()));
    }
    {
        Bytes packet;
        for(int v : {7,9,1,20,1,3}) word(packet,v);
        packet.insert(packet.end(),{'A',0xc3,0xa9});
        int32_t font=0,count=0;
        caribe_width::Slice rows[caribe_width::limit];
        caribe_width::Fit fit{};
        auto valid=[&](size_t n){return caribe_width::parse(packet.data(),n,7,font,count,rows,nullptr,&fit);};
        assert(valid(packet.size()) && fit.width==20 && fit.includeLast==1 && rows[0].size==3);
        for(size_t n=0;n<packet.size();++n) assert(!valid(n));
        packet[16]=2; assert(!valid(packet.size())); packet[16]=0;
        packet[14]=1; assert(!valid(packet.size())); packet[14]=0;
        assert(valid(packet.size()));
    }
    auto label=[](Bytes str,uint32_t flags=0) {
        Bytes packet(28);
        word(packet,flags);
        word(packet,int32_t(str.size()));
        packet.insert(packet.end(),str.begin(),str.end());
        packet.resize((packet.size()+6)&~size_t(3));
        return packet;
    };
    auto accepts=[](const Bytes &p){return caribe_label::text(p.data(),p.size());};
    auto menu=[](const Bytes &p){return caribe_label::text(p.data(),p.size(),true);};
    assert(!accepts(label({'_','Q'},0x200)) && menu(label({'_','Q'},0x200)));
    assert(!menu(label({'Q','_'},0x200)) && !menu(label({'_'},0x200)));
    assert(!menu(label({27,'x'},0x200)) && !menu(label({'Q'},0x400)));
    {
        auto text=label({'s','r','c'});
        text.erase(text.begin(),text.begin()+20);
        auto valid=[&](size_t n){return caribe_label::plain(text.data(),n,caribe_label::string_payload);};
        assert(valid(text.size()));
        for(size_t n=0;n<text.size();++n) assert(!valid(n));
        text[16]=0; assert(!valid(text.size())); text[16]='s';
        text.back()=1; assert(!valid(text.size()));
    }
    assert(accepts(label({})) && accepts(label({'C',0xc3,0xa9},0x101)) && accepts(label(Bytes(512,'a'))));
    assert(!accepts(label(Bytes(513,'a'))) && !accepts(label({'a',0})) && !accepts(label({0xc2,0x81})) &&
           !accepts(label({0xc3})) && !accepts(label({27,'r'})) && !accepts(label({'a'},3)) &&
           !accepts(label({'a'},0x1000)) && !accepts(label({'a'},12)));
    auto p=label({'a','b'});
    for(size_t n=0;n<p.size();++n) assert(!caribe_label::text(p.data(),n));
    p.back()=1; assert(!accepts(p)); p.back()=0;
    memset(p.data()+32,0xff,4); assert(!accepts(p));
    const auto valid = packet({{'i'}, {}, {0xc2,0x80}, {0xe0,0xa0,0x80}, {0xf4,0x8f,0xbf,0xbf}});
    assert(parse(valid));
    for (size_t n=0; n<valid.size(); ++n) assert(!parse(Bytes(valid.begin(),valid.begin()+n)));
    auto trailing = valid; trailing.push_back(0); assert(!parse(trailing));
    assert(!parse(valid, 8) && !parse(valid, -1) && !parse(packet({})));
    for (auto v : std::vector<Bytes>{{0x80}, {0xc1,0x80}, {0xc2}, {0xed,0xa0,0x80}, {0xe0,0x9f,0x80},
                                     {0xf0,0x8f,0xbf,0xbf}, {0xe2,0x41,0x80}, {0xf4,0x90,0x80,0x80},
                                     {0xf5,0x80,0x80,0x80}}) assert(!parse(packet({v})));
    assert(parse(packet(std::vector<Bytes>(32))) && !parse(packet(std::vector<Bytes>(33))));
    assert(parse(packet({Bytes(4080,'a')})) && !parse(packet({Bytes(4081,'a')})));
    auto bad_size = packet({{}}); memset(bad_size.data()+12, 0xff, 4); assert(!parse(bad_size));
}
