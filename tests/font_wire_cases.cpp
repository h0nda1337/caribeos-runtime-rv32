// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_font_wire.h"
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
