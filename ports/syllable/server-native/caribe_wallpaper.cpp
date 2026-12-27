// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_wallpaper.h"
#include "caribe_session.h"
#include <gui/image.h>
#include <gui/view.h>
#include <memory>
#include <png.h>
#include <stdexcept>

namespace caribe_wallpaper {
namespace {
constexpr int SourceWidth=1024,SourceHeight=768;

void read_bytes(png_structp png,png_bytep dst,png_size_t n) {
    auto *source=static_cast<os::StreamableIO*>(png_get_io_ptr(png));
    while(n) {
        ssize_t got=source->Read(dst,n);
        if(got<=0 || size_t(got)>n) png_error(png,"short wallpaper");
        n-=size_t(got);
        dst+=got;
    }
}

// Keep libpng's error return inside a frame with no C++ object lifetimes.
// Only the original non-interlaced, 8-bit RGB/RGBA resources are supported.
bool decode(os::StreamableIO *source,uint8 **dest,uint8 *line) {
    auto *png=png_create_read_struct(PNG_LIBPNG_VER_STRING,nullptr,nullptr,nullptr);
    if(!png) return false;
    auto *info=png_create_info_struct(png);
    if(!info || setjmp(png_jmpbuf(png))) {
        png_destroy_read_struct(&png,&info,nullptr);
        return false;
    }
    png_set_user_limits(png,SourceWidth,SourceHeight);
    png_set_read_fn(png,source,read_bytes);
    png_read_info(png,info);
    const int type=png_get_color_type(png,info);
    if(png_get_image_width(png,info)!=SourceWidth || png_get_image_height(png,info)!=SourceHeight ||
       png_get_interlace_type(png,info)!=PNG_INTERLACE_NONE || png_get_bit_depth(png,info)!=8 ||
       (type!=PNG_COLOR_TYPE_RGB && type!=PNG_COLOR_TYPE_RGBA)) png_error(png,"unsupported wallpaper");
    png_set_bgr(png);
    if(type==PNG_COLOR_TYPE_RGB) png_set_filler(png,255,PNG_FILLER_AFTER);
    png_read_update_info(png,info);
    if(png_get_rowbytes(png,info)!=SourceWidth*4) png_error(png,"unexpected wallpaper stride");
    int y=0;
    for(int row=0;row<SourceHeight;row++) {
        png_read_row(png,line,nullptr);
        if(y==Height || (2*y+1)*SourceHeight/(2*Height)!=row) continue;
        uint8 *out=dest[y/Rows]+(y%Rows)*Width*4;
        for(int x=0;x<Width;x++) {
            const uint8 *px=line+4*((2*x+1)*SourceWidth/(2*Width));
            // Flatten transparent pixels onto Desktop's own blue background.
            constexpr uint8 blue[]={170,110,58};
            for(int c=0;c<3;c++) out[c]=(px[c]*px[3]+blue[c]*(255-px[3])+127)/255;
            out[3]=255;
            out+=4;
        }
        ++y;
    }
    png_read_end(png,nullptr);
    png_destroy_read_struct(&png,&info,nullptr);
    return y==Height;
}

class BandsImage final : public os::Image {
    std::unique_ptr<os::Bitmap> tiles[Bands];
    bool valid=false;
public:
    const os::String ImageType() const override { return "CaribeWallpaper"; }
    os::Point GetSize() const override { return os::Point(Width,Height); }
    bool IsValid() const override { return valid; }
    status_t Save(os::StreamableIO*,const os::String&) override { return -1; }
    status_t Load(os::StreamableIO *source,const os::String&) override {
        if(!source || valid) return -1;
        std::unique_ptr<uint8[]> row(new uint8[SourceWidth*4]);
        uint8 *pixels[Bands]{};
        for(int n=0;n<Bands;n++) {
            tiles[n].reset(new os::Bitmap(Width,Rows,os::CS_RGB32));
            if(tiles[n]->GetBytesPerRow()!=Width*4 || !(pixels[n]=tiles[n]->LockRaster())) return -1;
        }
        valid=decode(source,pixels,row.get());
        for(auto &tile:tiles) tile->UnlockRaster();
        return valid ? 0 : -1;
    }
    void Draw(const os::Point &at,os::View *view) override {
        const os::Rect full(0,0,Width-1,Height-1);
        Draw(full,full+at,view);
    }
    void Draw(const os::Rect &src,const os::Rect &dst,os::View *view) override {
        if(!valid || !view || src.Size()!=dst.Size()) return;
        const auto offset=dst.LeftTop()-src.LeftTop();
        for(int n=0;n<Bands;n++) {
            const auto part=src & os::Rect(0,n*Rows,Width-1,(n+1)*Rows-1);
            if(part.IsValid()) view->DrawBitmap(tiles[n].get(),part-os::Point(0,n*Rows),part+offset);
        }
    }
};
}

os::Image *load(os::StreamableIO &source) {
    std::unique_ptr<BandsImage> image(new BandsImage);
    if(image->Load(&source,"image/png")) throw std::runtime_error("Desktop: invalid wallpaper");
    return image.release();
}
}
