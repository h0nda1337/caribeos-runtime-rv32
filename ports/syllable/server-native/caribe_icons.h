// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#pragma once
#include <gui/image.h>
#include <storage/memfile.h>
#include <cerrno>
#include <memory>
#include <stdexcept>
#include <vector>

namespace caribe_directory {
// IconView owns and deletes one Image per row. These handles share immutable
// Syllable BitmapImages; the last reference drops both native mappings.
class Icon final : public os::Image {
    std::shared_ptr<os::BitmapImage> source;
public:
    explicit Icon(const std::shared_ptr<os::BitmapImage> &image) : source(image) {}
    const os::String ImageType() const override { return source->ImageType(); }
    bool IsValid() const override { return source->IsValid(); }
    os::Point GetSize() const override { return source->GetSize(); }
    status_t Load(os::StreamableIO *,const os::String &) override { return -EROFS; }
    status_t Save(os::StreamableIO *,const os::String &) override { return -ENOTSUP; }
    status_t SetSize(const os::Point &) override { return -EROFS; }
    void Draw(const os::Point &at,os::View *view) override { source->Draw(at,view); }
    void Draw(const os::Rect &from,const os::Rect &to,os::View *view) override {
        source->Draw(from,to,view);
    }
};
struct Entry {
    os::String name;
    struct stat info{};
};
struct Snapshot {
    int32 generation=0;
    bool refresh=false;
    std::vector<Entry> pending;
    std::shared_ptr<os::BitmapImage> images[2];

    template<size_t N> Icon *image(bool directory,uint8 (&data)[N]) {
        auto &slot=images[directory];
        if(!slot) {
            os::MemFile input(data,N);
            auto bitmap=std::make_shared<os::BitmapImage>();
            if(bitmap->Load(&input) || !bitmap->IsValid())
                throw std::runtime_error("invalid directory icon");
            slot=bitmap;
        }
        return new Icon(slot);
    }
};
}
