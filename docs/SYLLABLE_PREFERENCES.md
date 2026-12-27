# Syllable Desktop Preferences on XNU RV32

Use matching `develop/syllable-native-v0.2` checkouts with the private
backbuffer kernel, the pinned Syllable source checkout, PNG providers,
RV32-musl toolchain and both firmware builds. From the runtime directory:

```powershell
.\testproject.ps1 -Mode preferences-check
.\testproject.ps1 -Mode preferences -Smp 2
```

The check rebuilds the guest and runs OpenSBI on one and two harts and
SecureSBI on two. The live profile uses OpenSBI. Both boot CaribeBootX,
the HFS+ disk and XNU. Nothing needs an X server or Wayland.

## Try it

1. Right-click the empty desktop, outside icons and windows. The
   supervisor opens the original Syllable Desktop Preferences program.
   Repeating the gesture reveals it instead of starting a second copy.
2. Choose Dark.png, Curve.png or None. Change the click, raise or label
   shadow settings. **Apply** updates the running session. **Undo**
   restores the controls to their values at panel launch. **Default**
   selects the upstream defaults. Use **Apply** after either action.
3. Close and reopen the panel to see the committed values. With single
   click enabled, click Work once to launch FileBrowser. Use Alt+F2 to
   inspect a different desktop and Alt+F1 to return.
4. Quit from the Dock. Both settings and Work are volatile. This does
   not make the system volume writable.

## Boundaries

* DesktopPrefs has its own ELF, Application, Window, attached resources,
  LayoutView, ListView, FrameView, CheckBox and Button controls. The
  original Directory code enumerates the read-only wallpaper directory.
  The panel is not a complete Preferences suite or a general event server.
* XNU authenticates the process behind each session-port event. The
  supervisor exchanges a bounded four-byte setting, not a filename from
  a client. It reads the initial window-raise state from AppServer and
  commits after acknowledgment by both Desktop and AppServer. Only
  Desktop's controller opens the file. Worker syscall permissions do not
  change. A second Apply during decode replaces the queued selection.
* libpng decodes the two pinned 1024x768 images in the RV32 guest, not
  on the host. Eight 800x75 shared RGB32 bitmaps keep each mapping
  below 256 KiB. The original IconView paints through its Image interface.
  AppServer accepts that additional bitmap shape only in the wallpaper
  profile for Desktop. Source artwork stays local; see
  [provenance](../THIRD_PARTY.md#desktop-preferences-and-local-artwork).
* Each gate checks 22 scanouts, including 406,266 background pixels per
  unobscured workspace against the two sources and solid color. It
  verifies the two preference processes and 48x48 icons, four committed
  changes, the one-click Work launch, PTY, Bash exit and page balance.
  Inspect `build/syllable-preferences-gates/verification.json` and the
  per-firmware serial logs. No screenshots or binaries are tracked.
* A second session on each firmware checks 29 more frames with Terminal,
  Work, AEdit, DesktopPrefs and About alive together. It fills more than
  56 shared bitmap slots, highlights all five menu entries, restores the
  minimized panel across desktops and vetoes the first logout. AEdit
  publishes six bytes, FileBrowser observes the rename, and Terminal
  runs an external `cat` with all clients still present. The console
  independently reads back the text after logout. The five private
  window buffers must return all 836 pages.
