// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include "caribe_peer.h"
#include "caribe_surface.h"
#include <atheos/msgport.h>
#include <cstdio>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

#define CHECK(x) do { if(!(x)) { \
    printf("[backbuffer] FAIL line=%d errno=%d: %s\n",__LINE__,errno,#x); \
    fflush(stdout); return 1; } } while(0)

using namespace caribe_surface;
namespace {
int arena(unsigned pages) {
    constexpr unsigned page=4096;
    constexpr int flags=MAP_PRIVATE|MAP_ANONYMOUS;
    auto map=[&](unsigned count) {
        return mmap(nullptr,count*page,PROT_READ|PROT_WRITE,flags,-1,0);
    };
    CHECK(map(pages+1)==MAP_FAILED && errno==ENOMEM);
    auto *base=static_cast<unsigned char*>(map(pages));
    CHECK(base!=MAP_FAILED);
    for(unsigned i=0;i<pages;++i) {
        auto *words=reinterpret_cast<volatile unsigned*>(base+i*page);
        CHECK(!words[0] && !words[1023]);
        words[0]=i+1;
        words[1023]=0x12340000U+i;
    }
    CHECK(map(1)==MAP_FAILED && errno==ENOMEM);
    // Cross a bitmap word and, in the desktop profile, the legacy ceiling.
    unsigned hole=pages==384 ? 255 : 127;
    CHECK(!munmap(base+hole*page,3*page));
    CHECK(map(4)==MAP_FAILED && errno==ENOMEM);
    CHECK(map(3)==base+hole*page);
    for(unsigned i=0;i<pages;++i) {
        auto *words=reinterpret_cast<volatile unsigned*>(base+i*page);
        bool cleared=i>=hole && i<hole+3;
        CHECK(words[0]==(cleared ? 0U : i+1));
        CHECK(words[1023]==(cleared ? 0U : 0x12340000U+i));
    }
    CHECK(!munmap(base,pages*page));
    printf("[backbuffer] anonymous pages=%u exhaustion, unique frames and zeroed hole PASS\n",pages);
    return 0;
}

struct Notice { port_id channel; area_id shared,private_id; };

caribe_area_request request(port_id channel,unsigned pages) {
    caribe_area_request r{};
    r.abi=CARIBE_AREA_ABI;
    r.operation=CARIBE_SURFACE_BACKBUFFER;
    r.id=channel;
    r.protection=AREA_READ|AREA_WRITE;
    r.size=pages*4096U;
    memcpy(r.name,"private",sizeof("private"));
    return r;
}
bool denied(caribe_area_request r,int reason) {
    return call(r)==-1 && errno==reason;
}
int server(int fd) {
    port_id listener=create_port("private-test",4);
    CHECK(listener>0 && !set_app_server_port(listener));
    CHECK(write(fd,&listener,sizeof(listener))==sizeof(listener));
    uint32 code;
    size_t length;
    CaribePeer peer{};
    CHECK(!caribe_peer_receive(listener,&code,nullptr,0,2000000,&length,&peer));
    CHECK(peer.pid==getppid() && peer.events>0 && !length && code==1);
    port_id channel=caribe_peer_channel(listener,peer.pid,peer.events);
    CHECK(channel>0);
    CHECK(denied(request(listener,1),EPERM));
    CHECK(denied(request(channel,0),EINVAL));
    CHECK(denied(request(channel,CARIBE_AREA_MAX_PAGES+1),EINVAL));
    auto invalid=request(channel,1);
    invalid.protection=AREA_READ;
    CHECK(denied(invalid,EINVAL));
    invalid=request(channel,1);
    invalid.address=CARIBE_AREA_BASE;
    CHECK(denied(invalid,EINVAL));
    void *shared=nullptr;
    area_id token=caribe_surface::map(channel,-1,4096,&shared);
    CHECK(token>0 && shared);
    *static_cast<volatile unsigned *>(shared)=0x12344321;
    auto first=request(channel,1);
    CHECK(!call(first));
    auto *pixels=reinterpret_cast<volatile unsigned *>(uintptr_t(first.address));
    CHECK(pixels && !pixels[0]);
    pixels[0]=0x11335577;
    Notice info{channel,token,area_id(first.id)};
    CHECK(write(fd,&info,sizeof(info))==sizeof(info) && !close(fd));
    CHECK(!caribe_peer_receive(channel,&code,nullptr,0,2000000,&length,&peer));
    CHECK(code==2 && !length && pixels[0]==0x11335577 &&
          *static_cast<volatile unsigned *>(shared)==0x76543210);
    CHECK(!release(token) && !release(first.id));
    CHECK(release(first.id)==-1 && errno==ENOENT);
    puts("[backbuffer] public peer roundtrip, private clone denied, stale release denied PASS");

    caribe_area_request live{},slots[CARIBE_BACKBUFFER_SLOTS];
    for(unsigned i=0;i<CARIBE_BACKBUFFER_SLOTS;++i) {
        slots[i]=request(channel,i ? 1 : CARIBE_AREA_MAX_PAGES);
        CHECK(!call(slots[i]) && slots[i].id!=first.id);
        auto *data=reinterpret_cast<volatile unsigned *>(uintptr_t(slots[i].address));
        for(unsigned offset=0;offset<slots[i].size/4;offset+=1024) {
            CHECK(!data[offset] && !data[offset+1023]);
            data[offset]=i+1;
            data[offset+1023]=0x1234+i;
        }
    }
    CHECK(denied(request(channel,1),ENOMEM));
    CHECK(!backbuffer_stats(live) && live.objects==CARIBE_BACKBUFFER_SLOTS && live.views==live.objects &&
          live.pages==CARIBE_AREA_MAX_PAGES+CARIBE_BACKBUFFER_SLOTS-1 &&
          live.allocations-live.frees==live.pages);
    for(unsigned i=0;i<CARIBE_BACKBUFFER_SLOTS;++i) {
        auto *data=reinterpret_cast<volatile unsigned *>(uintptr_t(slots[i].address));
        CHECK(data[0]==i+1 && data[slots[i].size/4-1]==0x1234+i);
        CHECK(!release(slots[i].id));
    }
    puts("[backbuffer] eight private views, 512-page maximum, exhaustion and recycle PASS");
    auto leaked=request(channel,CARIBE_AREA_MAX_PAGES);
    CHECK(!call(leaked));
    auto *data=reinterpret_cast<volatile unsigned *>(uintptr_t(leaked.address));
    for(unsigned i=0;i<leaked.size/4;++i) CHECK(!data[i]);
    memset(reinterpret_cast<void *>(uintptr_t(leaked.address)),0xa5,leaked.size);
    return 23; // Deliberately leave a full raster and both ports to exit teardown.
}
}

int main() {
    setvbuf(stdout,nullptr,_IONBF,0);
    caribe_area_request before{},after{},areas{},initial{};
    if(backbuffer_stats(before)) {
        CHECK(errno==ENOTSUP);
        CHECK(denied(request(1,1),ENOTSUP));
        CHECK(!arena(256));
        puts("[backbuffer] unavailable without native-desktop PASS");
        return 0;
    }
    CHECK(before.id==CARIBE_BACKBUFFER_SLOTS && before.source==CARIBE_AREA_MAX_PAGES);
    CHECK(!arena(384));
    CHECK(!before.objects && !before.views && !before.pages && !stats(initial));
    int fds[2],status;
    CHECK(!pipe(fds));
    pid_t child=fork();
    CHECK(child>=0);
    if(!child) {
        CHECK(!close(fds[0]));
        _exit(server(fds[1]));
    }
    port_id listener;
    CHECK(!close(fds[1]));
    CHECK(read(fds[0],&listener,sizeof(listener))==sizeof(listener) && listener==get_app_server_port());
    port_id events=create_port("private-events",4);
    CHECK(events>0 && !caribe_peer_send(listener,1,nullptr,0,2000000,events,0));
    Notice info{};
    CHECK(read(fds[0],&info,sizeof(info))==sizeof(info) && !close(fds[0]));
    CHECK(denied(request(info.channel,1),EPERM));
    void *pixels=nullptr;
    CHECK(caribe_surface::map(info.channel,info.private_id,4096,&pixels)==-1 && errno==EPERM);
    CHECK(release(info.private_id)==-1 && errno==EPERM);
    area_id share=caribe_surface::map(info.channel,info.shared,4096,&pixels);
    CHECK(share>0 && pixels && *static_cast<volatile unsigned *>(pixels)==0x12344321);
    *static_cast<volatile unsigned *>(pixels)=0x76543210;
    CHECK(!release(share));
    CHECK(!caribe_peer_send(info.channel,2,nullptr,0,2000000,events,0));
    CHECK(waitpid(child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==23);
    CHECK(!delete_port(events));
    CHECK(denied(request(info.channel,1),EPERM));
    CHECK(!backbuffer_stats(after) && !after.objects && !after.views && !after.pages);
    unsigned allocated=after.allocations-before.allocations;
    CHECK(allocated==2*CARIBE_AREA_MAX_PAGES+CARIBE_BACKBUFFER_SLOTS &&
          after.frees-before.frees==allocated);
    CHECK(!stats(areas) && areas.objects==initial.objects && areas.pages==initial.pages &&
          areas.views==initial.views && areas.allocations-initial.allocations==allocated+1 &&
          areas.frees-initial.frees==allocated+1);
    printf("[backbuffer] server=%d exit=23 allocated=%u released=%u live=0 PASS\n",
           int(child),allocated,after.frees-before.frees);
    return 0;
}
