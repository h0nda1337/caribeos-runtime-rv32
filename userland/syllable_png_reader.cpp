// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <translation/translator.h>
#include <util/resources.h>
#include <cstdio>
#include <memory>

namespace {
using os::TRANSLATOR_TYPE_IMAGE;
struct Icon { const char *name; int w,h; unsigned crc; };
constexpr Icon icons[]={
#include "pixel-index.inc"
};
int decode(os::Resources &assets,os::TranslatorFactory &factory,const Icon &icon) {
    std::unique_ptr<os::ResStream> stream(assets.GetResourceStream(icon.name));
    unsigned char bytes[137];
    if (!stream || stream->Read(bytes,8)!=8) return 3;
    os::Translator *raw=nullptr;
    if (factory.FindTranslator("",TRANSLATOR_TYPE_IMAGE,bytes,7,&raw)!=os::TranslatorFactory::ERR_NOT_ENOUGH_DATA ||
        raw || factory.FindTranslator("",TRANSLATOR_TYPE_IMAGE,bytes,8,&raw) || !raw) return 4;
    std::unique_ptr<os::Translator> tr(raw);
    if (tr->AddData(bytes,8,false)) return 5;
    ssize_t count=0;
    while ((count=stream->Read(bytes,sizeof(bytes)))>0)
        if (tr->AddData(bytes,count,false)) return 6;
    if (count || tr->AddData(nullptr,0,true)) return 7;
    os::BitmapHeader hdr{}; os::BitmapFrameHeader frame{};
    if (tr->Read(&hdr,sizeof(hdr))!=sizeof(hdr) || tr->Read(&frame,sizeof(frame))!=sizeof(frame) ||
        hdr.bh_header_size!=sizeof(hdr) || hdr.bh_flags || hdr.bh_frame_count!=1 || hdr.bh_color_space!=os::CS_RGB32 ||
        hdr.bh_bounds!=os::IRect(0,0,icon.w-1,icon.h-1) || hdr.bh_bytes_per_row!=icon.w*4 ||
        frame.bf_header_size!=sizeof(frame) || frame.bf_color_space!=hdr.bh_color_space ||
        frame.bf_frame!=hdr.bh_bounds || frame.bf_bytes_per_row!=hdr.bh_bytes_per_row ||
        frame.bf_data_size!=size_t(icon.w*icon.h*4)) return 8;
    unsigned crc=~0u; size_t pos=0;
    while ((count=tr->Read(bytes,sizeof(bytes)))>0) {
        pos+=count;
        for (ssize_t i=0;i<count;++i) {
            crc^=bytes[i];
            for (int b=0;b<8;++b) crc=(crc>>1)^(0xedb88320u&(0u-(crc&1)));
        }
    }
    if (count!=0 || pos!=frame.bf_data_size || ~crc!=icon.crc) {
        printf("pixel mismatch %s size=%u crc=%08x expected=%08x\n",icon.name,unsigned(pos),~crc,icon.crc);
        return 9;
    }
    printf("[syllable-png] %s %dx%d BGRA bytes=%u crc=%08x PASS\n",icon.name,icon.w,icon.h,unsigned(pos),~crc);
    return 0;
}
}
int main() try {
    os::Resources assets(0);
    auto *factory=os::TranslatorFactory::GetDefaultFactory();
    factory->LoadAll();
    if (factory->GetTranslatorCount()!=1) return 1;
    os::Translator *wrong=nullptr;
    unsigned char zeros[8]={};
    if (factory->FindTranslator("",TRANSLATOR_TYPE_IMAGE,zeros,sizeof(zeros),&wrong)!=os::TranslatorFactory::ERR_UNKNOWN_FORMAT ||
        wrong || factory->FindTranslator(TRANSLATOR_TYPE_IMAGE,"image/png",zeros,sizeof(zeros),&wrong)==0) return 2;
    for (const auto &icon:icons) {
        int rc=decode(assets,*factory,icon);
        if(rc) { printf("decode %s failed at %d\n",icon.name,rc); return rc; }
    }
    std::unique_ptr<os::ResStream> s(assets.GetResourceStream(icons[0].name));
    unsigned char sig[8];
    if (!s || s->Read(sig,8)!=8) return 10;
    std::unique_ptr<os::Translator> incomplete(factory->CreateTranslator(0));
    if (incomplete->AddData(sig,8,true)!=os::Translator::ERR_INVALID_DATA ||
        incomplete->Read(sig,1)!=os::Translator::ERR_INVALID_DATA) return 11;
    puts("[syllable-png] factory selection, progressive decode and incomplete-input rejection PASS");
    return 0;
} catch (...) { puts("PNG reader exception"); return 12; }
