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
#include "caribe_menu.h"
#include "caribe_session.h"
#include "looper_runtime.h"

namespace {
class Editor final : public os::Application {
public:
    Editor():Application("application/x-vnd.syllable-AEdit") {
        if(!SetCatalog("aedit.catalog")) throw std::runtime_error("missing aedit.catalog");
        os::TranslatorFactory::GetDefaultFactory()->LoadAll();
    }
    void HandleMessage(os::Message *message) override {
        if(!caribe_menu::dispatch(this,message)) os::Application::HandleMessage(message);
    }
};

// Only the controller touches the initrd. The Window worker edits a private copy.
caribe_document::Buffer document;
}

int main(int argc,char **argv) try {
    setbuf(stdout,nullptr);
    if(argc>2) return 2;
    char *path=argc==2 ? argv[1] : nullptr;
    int bytes=path ? caribe_document::load(path,strlen(path)+1,document) : 0;
    if(bytes<0) { fprintf(stderr,"[AEdit] load failed\n"); return 2; }
    std::unique_ptr<Editor> app(new Editor);
    auto frame=caribe_session::studio() ? os::Rect(276,207,787,582) : os::Rect(101,125,612,500);
    auto *win=new AEditWindow(frame,path,document);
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
