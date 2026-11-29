// Copyright (c) 2026 h0nda1337
// SPDX-License-Identifier: BSD-2-Clause
#include <gui/view.h>
#include <gui/window.h>
#include <util/application.h>

// Link frontier only. The app profile deliberately does not install this
// executable until window creation, event routing and paint are guest-tested.
int main() {
    auto app = new os::Application("application/caribe-window");
    auto window = new os::Window(os::Rect(24, 28, 319, 207), "window", "CaribeOS");
    window->AddChild(new os::View(os::Rect(8, 8, 160, 96), "content"));
    window->Show();
    app->Run();
    return 0;
}
