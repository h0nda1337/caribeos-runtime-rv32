// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
// Process and session bridge for the separate upstream GPL AEdit units.
#include <atheos/messages.h>
#include <util/application.h>
#include <translation/translator.h>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <memory>
#include <stdexcept>
#include <unistd.h>
#include "appwindow.h"
#include "caribe_document.h"
#include "caribe_editor.h"
#include "caribe_menu.h"
#include "caribe_session.h"
#include "looper_runtime.h"

namespace {
class Editor final : public os::Application {
    caribe_work::Document files_[2];
    AEditWindow *window_=nullptr;
    int32 ticket_=0;

    void respond(bool clean) {
        const uint32 code=clean ? caribe_logout::Leave : caribe_logout::Stay;
        if(caribe_peer_send(caribe_session::listener(),code,&ticket_,sizeof(ticket_),200000,0,0))
            caribe_session::record("[AEdit] logout response deferred\n");
        caribe_editor::review.store(caribe_editor::Clear);
    }
public:
    Editor():Application("application/x-vnd.syllable-AEdit") {
        if(!SetCatalog("aedit.catalog")) throw std::runtime_error("missing aedit.catalog");
        os::TranslatorFactory::GetDefaultFactory()->LoadAll();
    }
    void attach(AEditWindow *window,const char *path,const struct stat &snapshot) {
        window_=window;
        files_[0].opened(path,snapshot);
    }
    void HandleMessage(os::Message *message) override {
        using namespace caribe_editor;
        if(enabled && message->GetCode()==caribe_logout::Ask) {
            int32 ticket=0;
            if(!window_ || message->FindInt32("ticket",&ticket) || ticket<=0 || review.load()!=Clear) return;
            ticket_=ticket;
            review.store(Waiting);
            if(window_->PostMessage(caribe_logout::Inspect,window_)) respond(false);
            return;
        }
        if(enabled && message->GetCode()==caribe_logout::Decide) {
            unsigned decision=review.load();
            if(decision==Approved || decision==Veto) respond(decision==Approved);
            return;
        }
        if(message->GetCode()==ReadDrop) {
            unsigned expected=DropQueued;
            if(!enabled || !window_ || !phase.compare_exchange_strong(expected,Reading)) return;
            struct stat snapshot{};
            auto &file=drop.file;
            int bytes=caribe_document::load(file.path,strlen(file.path)+1,drop.text,&snapshot);
            drop.error=bytes<0 ? EINVAL : file.matches(snapshot) ? 0 : ESTALE;
            if(!drop.error) files_[drop.current^1].opened(file.path,snapshot);
            caribe_session::record("[drop] read editor=%d inode=%lld bytes=%d error=%d\n",
                                   int(getpid()),(long long)file.inode,bytes,drop.error);
            phase.store(Loaded,std::memory_order_release);
            if(window_->PostMessage(FinishDrop,window_))
                fprintf(stderr,"[AEdit] drop completion delivery failed\n");
            return;
        }
        if(message->GetCode()==Submit) {
            unsigned expected=Queued;
            if(!enabled || !window_ || !phase.compare_exchange_strong(expected,Writing)) return;
            job.error=files_[drop.current].publish(job.name,job.data,job.length,job.replace);
            caribe_session::record("[AEdit] publish pid=%d name=%s bytes=%u replace=%d error=%d\n",
                int(getpid()),job.name,unsigned(job.length),int(job.replace),job.error);
            phase.store(Done,std::memory_order_release);
            if(window_->PostMessage(Completed,window_))
                fprintf(stderr,"[AEdit] save completion delivery failed\n");
            return;
        }
        if(!caribe_menu::dispatch(this,message)) os::Application::HandleMessage(message);
    }
};

// Only the controller touches files. The Window worker edits a private copy.
caribe_document::Buffer document;
}

int main(int argc,char **argv) try {
    setbuf(stdout,nullptr);
    if(argc>2) return 2;
    char *path=argc==2 ? argv[1] : nullptr;
    struct stat snapshot{};
    int bytes=path ? caribe_document::load(path,strlen(path)+1,document,&snapshot) : 0;
    if(bytes<0) { fprintf(stderr,"[AEdit] load failed\n"); return 2; }
    std::unique_ptr<Editor> app(new Editor);
    caribe_editor::enabled=caribe_work::available();
    auto frame=caribe_session::studio() ? os::Rect(276,207,787,582) : os::Rect(101,125,612,500);
    auto *win=new AEditWindow(frame,path,document);
    app->attach(win,path,snapshot);
    win->Show();
    win->MakeFocus();
    if(caribe_session::listener()>0) caribe_session::ready(app->GetMsgPort());
    caribe_session::record("[AEdit] controller=%d worker=%d bytes=%d path=%s\n",int(getpid()),int(win->GetThread()),
           bytes,path ? path : "(new)");
    app.release()->Run();
    caribe_menu::reap(nullptr);
    caribe_looper_flush_debug();
    if(os::Application::GetInstance() || caribe_syllable_threads_shutdown()) return 3;
    puts("[AEdit] window worker joined PASS");
    return 0;
} catch(const std::exception &e) {
    fprintf(stderr,"[AEdit] %s errno=%d\n",e.what(),errno);
    return 2;
}
