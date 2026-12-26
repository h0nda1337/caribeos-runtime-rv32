// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <atheos/messages.h>
#include <atheos/msgport.h>
#include <appserver/protocol.h>
#include <gui/bitmap.h>
#include <gui/exceptions.h>
#include <gui/image.h>
#include <gui/window.h>
#include <translation/translator.h>
#include <util/application.h>
#include <util/message.h>
#include <util/resources.h>
#include <atomic>
#include <cstdio>
#include <memory>
#include <stdexcept>
#include "thread_runtime.h"
#include "looper_runtime.h"
#include "caribe_surface.h"
#include "caribe_bitmap_client.h"

using namespace os;
namespace {
struct Icon { const char *name; int w,h; unsigned crc; };
constexpr Icon icons[]={
#include "pixel-index.inc"
};
std::atomic<int> closes{0},detaches{0},painted{0};
caribe_area_request initial{};
constexpr uint32 image_ready=0x4342494d;
class GalleryApp final : public Application {
public:
    GalleryApp(): Application("application/caribe-bitmap-gallery") {}
    void HandleMessage(Message *msg) override {
        if(msg->GetCode()!=image_ready) { Application::HandleMessage(msg); return; }
        puts("[syllable-gallery] eight original shared bitmaps painted");
        fflush(stdout);
    }
};
void check_areas(unsigned extra, unsigned pages) {
    caribe_area_request now{};
    if(caribe_surface::stats(now) || now.objects!=initial.objects+extra ||
       now.views!=initial.views+2*extra || now.pages!=initial.pages+pages ||
       (now.allocations-initial.allocations)-(now.frees-initial.frees)!=pages)
        throw std::runtime_error("inconsistent shared-area accounting");
}
void check_local(unsigned objects,unsigned pages) {
    caribe_area_request now{};
    if(caribe_surface::local_stats(now) || now.objects!=objects || now.views!=objects ||
       now.pages!=pages || now.allocations || now.frees)
        throw std::runtime_error("incorrect client surface counts");
}
void verify_surface_contract() {
    port_id port=Application::GetInstance()->GetAppPort();
    void *pixels=nullptr;
    if(caribe_surface::map(port,-1,4,&pixels)!=-1 || errno!=EPERM)
        throw std::runtime_error("client surface creation");
    AR_CreateBitmap_s req{};
    req.nWidth=257; req.nHeight=1;
    req.eColorSpc=CS_RGB32; req.nFlags=Bitmap::SHARE_FRAMEBUFFER;
    AR_CreateBitmapReply_s reply(-EIO,-1);
    if(caribe_bitmap_rpc(port,AR_CREATE_BITMAP,req,reply,&req.hReply) ||
       reply.m_hHandle!=-EINVAL || reply.m_hArea!=-1)
        throw std::runtime_error("oversized bitmap");
    req.nWidth=1;
    if(caribe_bitmap_rpc(port,AR_CREATE_BITMAP,req,reply,&req.hReply) ||
       reply.m_hHandle<0 || reply.m_hArea<0)
        throw std::runtime_error("create test bitmap");
    area_id src=reply.m_hArea;
    check_local(0,0); // Server has a bitmap, client has no view yet.
    caribe_area_request foreign{};
    foreign.abi=CARIBE_AREA_ABI;
    foreign.operation=CARIBE_SURFACE_LOCAL_STATS;
    foreign.id=src;
    if(caribe_surface::call(foreign)!=-1 || errno!=EINVAL)
        throw std::runtime_error("local query accepted a caller-supplied handle");
    if(clone_area("ordinary",&pixels,AREA_READ|AREA_WRITE,AREA_NO_LOCK,src)!=-1 || errno!=EPERM ||
       caribe_surface::map(port,src,8192,&pixels)!=-1 || errno!=EPERM || pixels)
        throw std::runtime_error("wrong access or size");
    area_id view=caribe_surface::map(port,src,4,&pixels);
    if(view<0 || !pixels) throw std::runtime_error("valid grant consumed on rejection");
    check_local(1,1);
    check_areas(1,1);
    if(caribe_surface::map(port,src,4,&pixels)!=-1 || errno!=EPERM ||
       delete_area(view)!=-1 || errno!=EPERM ||
       caribe_surface::release(view) || caribe_surface::release(view)!=-1 || errno!=ENOENT)
        throw std::runtime_error("grant reuse or invalid release");
    check_local(0,0); // Server's bitmap remains live until AR_DELETE_BITMAP.
    AR_DeleteBitmap_s del(reply.m_hHandle);
    int status=-EIO;
    if(caribe_bitmap_rpc(port,AR_DELETE_BITMAP,del,status) || status ||
       caribe_bitmap_rpc(port,AR_DELETE_BITMAP,del,status) || status!=-ENOENT)
        throw std::runtime_error("server bitmap lifetime");
    check_areas(0,0);
    puts("[syllable-gallery] per-process views isolated from server lifetime PASS");
    puts("[syllable-gallery] ownership, size, single clone and release checks PASS");
}
class Gallery final : public View {
    std::unique_ptr<BitmapImage> images[8];
public:
    Gallery() : View(Rect(0,0,351,143),"icons",CF_FOLLOW_NONE,WID_WILL_DRAW) {
        Resources resources(0);
        if(caribe_surface::stats(initial)) throw std::runtime_error("native surfaces disabled");
        verify_surface_contract();
        try {
            Bitmap sanity(1,1,CS_RGB32,Bitmap::SHARE_FRAMEBUFFER);
            check_areas(1,1);
            if(!sanity.LockRaster()) throw std::runtime_error("bitmap mapping unavailable");
            sanity.UnlockRaster();
        } catch(const GeneralFailure &e) {
            fprintf(stderr,"syllable-gallery: shared bitmap: %s (%d)\n",e.what(),e.code());
            throw;
        }
        check_areas(0,0);
        puts("[syllable-gallery] 1x1 shared, two views, last release reclaimed page PASS");
        TranslatorFactory::GetDefaultFactory()->LoadAll();
        for(unsigned i=0;i<8;i++) {
            auto &icon=icons[i];
            std::unique_ptr<ResStream> stream(resources.GetResourceStream(icon.name));
            images[i].reset(new BitmapImage(uint32(0)));
            if(!stream) throw std::runtime_error("resource stream unavailable");
            int rc=images[i]->Load(stream.get());
            if(rc || !images[i]->IsValid()) {
                fprintf(stderr,"syllable-gallery: decode failed at %s (%d)\n",icon.name,rc);
                throw std::runtime_error(icon.name);
            }
            if(images[i]->GetSize()!=Point(icon.w,icon.h)) throw std::runtime_error("bitmap dimensions");
            auto *b=images[i]->LockBitmap();
            auto *r=b->LockRaster();
            unsigned crc=~0u;
            for(int y=0;y<icon.h;y++) for(int x=0;x<icon.w*4;x++) {
                crc^=r[y*b->GetBytesPerRow()+x];
                for(int bit=0;bit<8;bit++) crc=(crc>>1)^(0xedb88320u & -(crc&1));
            }
            b->UnlockRaster(); images[i]->UnlockBitmap();
            if(~crc!=icon.crc) throw std::runtime_error("shared raster CRC");
        }
        check_areas(8,10);
        check_local(8,10);
    }
    void Paint(const Rect &) override {
        FillRect(GetBounds(),Color32_s(226,237,239));
        SetDrawingMode(DM_BLEND);
        for(int i=0;i<8;i++)
            images[i]->Draw(Point(44+88*(i%4)-icons[i].w/2,36+72*(i/4)-icons[i].h/2),this);
        SetDrawingMode(DM_COPY);
        if(!painted.exchange(1)) {
            auto *app=Application::GetInstance();
            Message msg(image_ready);
            app->PostMessage(&msg,app);
        }
    }
    void DetachedFromWindow() override {
        for(auto &image:images) image.reset();
        ++detaches;
        View::DetachedFromWindow();
    }
};
class GalleryWindow final : public Window {
public:
    GalleryWindow(): Window(Rect(144,128,495,271),"gallery","FileBrowser: iconos",WND_SINGLEBUFFER) {}
    bool OkToQuit() override { ++closes; Application::GetInstance()->PostMessage(M_QUIT); return false; }
};
}
int main() try {
    std::unique_ptr<GalleryApp> app(new GalleryApp);
    std::unique_ptr<Gallery> gallery(new Gallery);
    auto *window=new GalleryWindow;
    port_id events=window->GetMsgPort();
    window->AddChild(gallery.get()); gallery.release(); window->Show();
    app.release()->Run();
    caribe_looper_flush_debug();
    check_areas(0,0);
    port_info info{};
    if(!painted || closes!=1 || detaches!=1 || Application::GetInstance() ||
       !get_port_info(events,&info) || errno!=ENOENT || caribe_syllable_threads_shutdown()) return 2;
    puts("[syllable-gallery] decoration close, bitmap cleanup and worker join PASS");
    return 0;
} catch(const std::exception &e) { fprintf(stderr,"syllable-gallery: %s\n",e.what()); return 3; }
