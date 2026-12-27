# Dragging Work files into Syllable AEdit

This is the native Syllable drag path, not a host clipboard bridge. With
matching XNU and runtime checkouts, [boot the graphical profile](SYLLABLE_GRAPHICAL.md).
In the guest Terminal:

```sh
cd Desktop/Work
echo Alpha >one.txt
echo Beta >two.txt
```

Double-click Work on the Desktop. Open AEdit from the Dock menu. Hold the
left button over one file in FileBrowser, move until the outline appears and
release over AEdit's **text area**. Type, press Ctrl+S and run
`cat one.txt two.txt` in Terminal. Save a dirty document before dropping
another file. Escape cancels delivery; releasing outside the editor cannot
load a document. These files live in RAM, not on the HFS+ boot volume.

## Boundaries

- The session controller binds the FileBrowser and AEdit identities to
  AppServer. The original IconDirectoryView uses Syllable's
  `View::BeginDrag` for one regular file in Work. The server checks the
  left-button capture and originating window port. It draws a bounded
  SrvSprite and only attaches the rebuilt reference on release at AEdit.
  Hover events and unrelated windows do not receive file contents or paths.
- The typed payload contains a path, inode and nanosecond modification
  time. No client bitmap, descriptor, pointer or arbitrary message is
  forwarded as the payload. This is not a general cross-application pasteboard.
- AEdit's window queues the request. Its Application controller opens and
  validates the regular file (UTF-8 text, at most 4096 bytes), checks the
  snapshot and stages the next save version separately. The window must
  still be clean when the reply arrives. Only a successful load switches
  the document, clears undo and changes the save target.
- FileBrowser listens for Work modifications. It refreshes a single file's
  size and version in place for the same directory generation. Name
  changes, multiple affected names or overflow request a rescan. If Bash
  changes a file during a drag, AEdit reports the stale version. Start a
  fresh drag to open the new contents. Saving still uses the kernel's
  [guarded publication operation](SYLLABLE_WORK.md).

## Reproduce

Run `.\testproject.ps1 -Mode drop-check` from the runtime repository.
This isolated matrix uses the writer image and the console session launcher.
To reuse a fresh graphical provider build, run
`python scripts/test-syllable-desktop.py --drop --matrix` in the configured
build environment. For direct interactive boot use
`.\testproject.ps1 -Mode graphical-check` then
`.\testproject.ps1 -Mode graphical -Smp 2`.

The [normal trace oracle](evidence/syllable-work-20261227/drop.json)
covers cancellation, release elsewhere, a dirty-buffer refusal, both
successful saves, undo isolation and an independent cat. The
[race oracle](evidence/syllable-work-20261227/drop-race.json) covers a
same-inode, same-length shell overwrite while the button is held, rejection
of the stale reference, retry, atomic replacement and reopening. Each
case checks two successive RGB matches per state, PID-bound delivery,
PTY traffic, file contents from a separate Bash, buffer reclamation and
shutdown. OpenSBI runs both on one and two harts; SecureSBI runs both on
two. Inspect `build/syllable-drop-gates/verification.json` and the local
per-boot PNGs and serial logs. The README illustrates the separate direct
boot test. The disk and the isolated drop-check captures stay local.
