# Syllable workspaces on XNU RV32

Use matching `develop/syllable-native-v0.2` kernel and runtime builds.
Follow [Work prerequisites](SYLLABLE_WORK.md), then in this directory:

```powershell
.\testproject.ps1 -Mode spaces-check
.\testproject.ps1 -Mode spaces -Smp 2
```

The live profile runs the original Switcher and Clock views in Syllable
Dock. At the right of the panel click a number to switch, or either arrow
to browse groups of four. Paging does not activate a desktop. The active
one turns red **after** AppServer acknowledges the change. The test
profile omits the moving clock for exact full-screen RGB comparisons.

To exchange text between Terminal and AEdit, see the
[guest clipboard](SYLLABLE_TERMINAL.md#terminal-and-aedit).
To test zoom, drag resizing, live save/rename controls and PTY sizes,
see [window geometry](SYLLABLE_TERMINAL.md#window-geometry).

1. Open **Work** from the desktop near Terminal on desktop 1.
2. Switch to 2. Open AEdit in the Dock menu, type some text, press
   Ctrl+S and enter `note.txt`.
3. Reopen Terminal from the Dock menu. It brings back the existing Bash
   on desktop 1. FileBrowser has already received the change. Run
   `cat Desktop/Work/note.txt; echo`.
4. Return to AEdit, edit again and minimize. From desktop 1 use Dock
   Quit. The editor can veto logout. Its workspace becomes active and
   it is restored for review. Cancel, save or discard the changes, then
   request Quit again. Quit ends **all** workspaces.

Work is a single, volatile XNU mount shared by the applications. It does
not survive a VM reset. There is one running instance of each application
per session, not 32 independent logins. No session is persisted to HFS+.

## Native path

The local build pins the upstream Switcher source and arrow images by
digest. Dock links it statically; the [license boundary](../THIRD_PARTY.md#workspace-switcher)
also covers its assets. The session enables it with
`CARIBE_DOCK_SWITCHER=1`. Other profiles do not request it.

- Switcher calls Syllable Desktop activation. AppServer accepts a single
  in-range desktop index from the registered Dock PID. It refuses a switch
  during a popup, button grab or drag. A normal click never transfers
  focus to the panel.
- Syllable's server changes its desktop window lists and focus stacks;
  Dock and Desktop remain present. It shares one 800x600 display mode
  across all 32 lists. There is no host window manager, X11, Wayland,
  screenshot substitution, GPU mode change or second server.
- The supervisor can reveal an existing task from its registered event
  port. AppServer checks both the XNU peer and the port and resolves the
  live window by owner and target. It derives the destination from the
  single-bit desktop mask. No supplied window address, coordinate,
  desktop number or move command is accepted.
- Normal clients retain the 16-bitmap limit. Only the registered Dock may
  allocate ten additional icons of at most 32x32: five cached highlights,
  the menu arrow and four minimized tasks. Kernel area limits are unchanged.

## Proof and limits

`spaces-check` rebuilds the providers and runs three independent GUI
sessions on each of OpenSBI UP, OpenSBI SMP2 and SecureSBI SMP2. Each
boots a private HFS+ image through CaribeBootX. Inspect
`build/syllable-spaces-gates/<case>/`, including `pressure/`, `reveal/`,
`serial.txt`, PNGs and the suite-level `verification.json`.

- [Switching](evidence/syllable-work-20261227/spaces-scanouts.json):
  24 frames, seven changes of focus, a partially typed Bash line, an
  inactive FileBrowser notification, an editor and About on desktop 32.
- [Icon pressure](evidence/syllable-work-20261227/spaces-pressure.json):
  18 frames, all menu highlights, all four applications minimized and a
  complete window lifecycle at the bitmap ceiling.
- [Application recovery](evidence/syllable-work-20261227/spaces-reveal.json):
  20 frames, two ordinary switches, a dirty minimized editor veto,
  three identity-checked reveals, one save, PTY readback, clean quit and
  an independent serial Bash readback without a trailing newline.

The runner checks identities, framebuffer contents, resource return and
PID 1 reaping. This is not a dynamic plugin loader, multi-user isolation,
per-desktop settings, window migration or an unrestricted Syllable port.
