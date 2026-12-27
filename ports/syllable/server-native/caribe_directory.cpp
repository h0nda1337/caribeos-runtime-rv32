// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_directory.h"
#include "caribe_session.h"
#include "caribe_workfile.h"
#include <gui/icondirview.h>
#include <dirent.h>
#include <sys/stat.h>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>

using namespace os;

bool os_priv::DirKeeper::Dispatch(Message *request,const Messenger &target,const char *app) {
    const uint32 code=request->GetCode();
    if(code!=Read && code!=Presented) return false;
    int32 generation=0, count=0, error=0;
    const char *path=nullptr;
    if(request->FindInt32("generation",&generation) || generation<=0 ||
       request->FindString("path",&path) || !path || *path!='/' || strlen(path)>=PATH_MAX)
        return true;
    if(code==Presented) {
        if(!request->FindInt32("count",&count) && !request->FindInt32("error",&error)) {
            caribe_session::record("[%s] layout generation=%d path=%s icons=%d error=%d\n",
                                   app,generation,path,count,error);
        }
        return true;
    }
    // Disk syscalls stay on the Application thread. Bounded batches avoid
    // filling the native port with one message per file during a large scan.
    std::unique_ptr<DIR,decltype(&closedir)> dir(opendir(path),closedir);
    if(!dir) error=errno;
    bool end=false;
    while(!error && !end) {
        Message page(IconDirectoryView::M_ADD_ENTRY);
        int32 length=0;
        if(page.AddInt32("generation",generation) || page.AddInt32("offset",count)) {
            error=ENOMEM; break;
        }
        while(length<PageSize) {
            errno=0;
            dirent *entry=readdir(dir.get());
            if(!entry) { error=errno; end=true; break; }
            const char *name=entry->d_name;
            if(!strcmp(name,".") || !strcmp(name,"..")) continue;
            if(!*name || strchr(name,'/') || strlen(name)>255) { error=EINVAL; break; }
            if(count+length>=MaxEntries) { error=EOVERFLOW; break; }
            std::string full=path;
            if(full.back()!='/') full+='/';
            full+=name;
            struct stat st{};
            if(lstat(full.c_str(),&st)) {
                // A concurrent rename or unlink queues another Work scan.
                if(errno==ENOENT && !strcmp(path,caribe_work::root)) continue;
                error=errno; break;
            }
            if(page.AddString("name",name) || page.AddInt32("mode",st.st_mode) ||
               page.AddInt64("size",st.st_size)) { error=ENOMEM; break; }
#ifdef CARIBE_SYLLABLE_ENTRIES
            if(!strcmp(path,caribe_work::root) &&
               (page.AddInt64("ino",st.st_ino) ||
                page.AddInt64("mtime",int64(st.st_mtim.tv_sec)*1000000000+st.st_mtim.tv_nsec))) {
                error=ENOMEM; break;
            }
#endif
            caribe_session::record("[%s] entry generation=%d type=%c name=%s\n",
                                   app,generation,S_ISDIR(st.st_mode)?'d':S_ISLNK(st.st_mode)?'l':'f',name);
            ++length;
        }
        if(error || !length) break;
        if(page.AddInt32("count",length) || page.GetFlattenedSize()>8192 ||
           target.SendMessage(&page,static_cast<Handler*>(nullptr),200000)) {
            error=EIO; break;
        }
        count+=length;
    }
    Message done(IconDirectoryView::M_LAYOUT);
    if(done.AddInt32("generation",generation) || done.AddInt32("count",count) ||
       done.AddInt32("error",error) || target.SendMessage(&done,static_cast<Handler*>(nullptr),200000))
        fprintf(stderr,"FileBrowser: directory delivery failed\n");
    return true;
}
