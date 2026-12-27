# Volatile Documents on XNU RV32

The optional `native-work` token exposes `/home/guest/Desktop/Work` only
if the parent exists and the initrd contains no entry to shadow. This is
guest RAM. **All documents disappear when QEMU exits or reboots.** The
initrd and HFS+ disk are not writable. The feature is independent of the
window server, Wayland and X11.

## Graphical Session

From the runtime tree with the matching XNU self-image, follow the
[Studio prerequisites](SYLLABLE_STUDIO.md). Then run:

```powershell
.\testproject.ps1 -Mode writer-check
.\testproject.ps1 -Mode writer -Smp 2
```

1. Open AEdit from the Dock. Type a note and press Ctrl+S. Replace the
   selected name with `demo.txt`, then press Enter or click Save.
2. Close AEdit and double-click **Work** on the desktop. Double-click
   the file in FileBrowser to reopen it. New, removed and renamed entries
   appear automatically. Use the circular arrows to refresh metadata
   after changing a file in place.
3. Edit and save with Ctrl+S. In Terminal try `cd Desktop/Work` and
   `cat demo.txt; echo`. Ctrl+Shift+S or File > Save as creates a new copy.
4. Try `echo external > demo.txt` while the document is still open. Edit
   the original text in AEdit and save. The editor now asks for a different
   name. Save as `copy.txt` and compare the files with `cat`.
5. Closing a modified document or pressing Ctrl+Q offers Save, Cancel
   and Discard. Escape cancels. In Writer, Quit in the Dock asks AEdit
   first. An unsaved edit or an unfinished Save As cancels the quit.
   Finish the edit or explicitly discard it, then choose Quit again.
   A successful Quit ends the **whole** session including the VM.
   Even saved files in Work disappear when the VM ends.
6. In Work, select one file. Press F2 or right-click and choose Rename.
   Use Enter to accept or Escape to cancel. Delete opens a separate
   confirmation. Its name is read-only, Enter does not remove anything,
   and only the Delete button commits the removal. There is no trash.

The Work bar uses Syllable's own Button, TextView and StringView in the
existing AEditWindow. This is not a general file requester. Only one
document is open at a time. Names are single UTF-8 components, 1-63 bytes,
with no leading dot, outer spaces, slashes, backslashes or control
characters. AEdit normalizes CRLF input to LF. Read-only documents open
as source material; Save asks for a new name in Work.

### Publication and Rendering

The window worker captures the bytes, name and intent before it asks the
Application controller to save. Neither an IPC payload nor a window
worker supplies a file descriptor. The controller writes an unnamed
Work file. XNU publishes it under the Work lock, checking either absence
or the inode and modification time of the last read or committed version.
The visible file is never truncated to stage an edit. A changed or
deleted original returns ESTALE; a duplicate copy returns EEXIST.
Failed staging is reclaimed on close. The editor compares the buffer
again on completion, so typing during a save cannot mark newer edits
as saved or close the changed document.

AppServer drains up to six queued requests per window and dispatches
two input events per pass. It finishes each input batch before fetching
another. Its render validator projects parent resizes in packet order
before checking child rectangles. The application still acknowledges
pending paint events on hidden views, without drawing stale controls.
Popup menu dismissal runs on the menu bar's owning looper.

The writer matrix uses the real QEMU keyboard and tablet, private HFS+
images, the production session and separate 800x600 RGB references for
the [main session](evidence/syllable-work-20261227/writer-scanouts.json)
and [name limits](evidence/syllable-work-20261227/writer-boundaries.json),
plus the file command and logout sessions below.
Each expected screen must match twice. After logout the independent
serial Bash checks the files again before process, descriptor, memory
and Work accounting is verified. Traces, images and the report are in
`build/syllable-writer-gates/`. No graphical binary or artwork is bundled.

## Check the Kernel

Use matching development branches of the XNU and runtime repositories.
With the normal RV32 kernel and Bash prerequisites built, run:

```powershell
.\testproject.ps1 -Mode work-check
```

For the extended run:

```powershell
python scripts/test-syllable-work.py --matrix --repeat 32
```

Each case uses the real CBX boot path on a private disk. Find raw traces
and the machine-readable report under `build/syllable-work-gates/`.
[The extended receipt](evidence/syllable-work-20261227/kernel-gates.json)
contains the input digests, totals and per-boot serial digests. Serial
output includes timings; the verifier checks state, not a fixed UART hash.

- The baseline boots two harts without the token. An extra boot explicitly
  requests the mount over an existing initrd child and verifies refusal.
- OpenSBI with one and two harts and SecureSBI with two harts run the
  writable cases. The interactive GNU Bash creates and appends to a file.
  A separate musl program checks the bytes and removes it.
- Each writable round exercises 512 ordered records from independent
  appending processes, then 64 pipe-synchronized replacements. A descriptor
  opened before replacement must retain the old contents while the new
  name exposes only the new version. The processes stay on hart 0.
- The test also exhausts descriptors and nodes, retries after failure,
  checks directory cookies, invalid vectors, truncation, sparse holes,
  rename, unlink, close-on-exec and unlinked descriptor metadata.
  Process, pipe, page-map and OFD deltas must balance. All three Work
  counters must return to zero.
- The guarded publish test writes an unnamed file, rejects malformed
  requests and a duplicate create, changes the original in place, then
  attempts to save against the stale version. It also covers replacement
  by a different inode, abandoned staging and descriptor reuse.

## Directory Notifications

The Linux personality on XNU implements a bounded subset of inotify.
Only the mounted Work directory accepts a watch. An existing initrd path
returns ENOTSUP; a missing path returns ENOENT. No host directory is watched.
Each of the 16 available open descriptions can watch the directory once.
Duplicating or inheriting the descriptor shares its queue. The last close
drops the queue and removes the descriptor from epoll before recycling it.

Names are delivered in whole inotify records. Consecutive identical name
events can coalesce. Both halves of a move carry the same nonzero cookie.
The first 16 records survive overflow; a reserved IN_Q_OVERFLOW tells the
reader to enumerate again. There are open, access, write, close, create,
remove and move notifications, not recursive or general VFS watches.
Writing or abandoning an unnamed staging file is silent. A successful
publication emits a create or modify event in the same locked operation.
Blocked readers and pollers are notified after releasing the Work lock.

In the Writer session the original FileBrowser Application registers for
name changes **before** scanning Work. Its 125 ms Syllable timer drains
only the nonblocking event descriptor. It does not poll directory contents.
One batch, including an overflow, requests one complete rescan through
the view's existing Messenger. A busy scan retains subsequent events in
the kernel. Out-of-date generations cannot overwrite a later navigation.
The Window owns layout and restores selected names still present. Leaving
Work removes the timer and closes the descriptor. A rename does not carry
selection to a new name. The view does not reload open editor buffers.

The 27 main Writer scanouts verify creation by both AEdit and Terminal's
Bash without a click on Reload, a manual refresh between those operations,
and detachment on navigation to the parent. The original console then
reads all three files. Another 21 scanouts exercise the name and input
boundaries. The read-only Studio and standalone FileBrowser profiles
do not enable the Work mount.

```powershell
.\testproject.ps1 -Mode watch-check
python scripts/test-syllable-watch.py --matrix --repeat 32
```

The [extended receipt](evidence/syllable-work-20261227/watch-gates.json)
summarizes four independent boots. The control checks for phantom watches
without Work. The three mounted cases check blocking read, poll and epoll,
mask changes, one-shot watches, rename cookies, short buffers, a fault in
the second vector, conflict rollback, overflow, task exit and repeated
descriptor reuse. They also check move and removal conflicts, malformed
requests, wrong descriptors, and retention of open but unlinked data.
Raw UART traces and counters are local to
`build/syllable-watch-gates/`.

## Guarded Changes

The [Work ABI](../include/uapi/caribe_work.h) accepts two operations on an
open directory descriptor for Work, not an arbitrary current directory.
`CARIBE_WORK_MOVE` takes a 144-byte record and always refuses to replace
an existing destination. `CARIBE_WORK_REMOVE` takes the 80-byte source
record alone; an empty destination on MOVE never means deletion. Both
require a source name, a nonzero inode and the original nanosecond mtime.
Comparison and mutation share one Work lock. A missing, newly created or
edited source fails with ESTALE and has no directory event. A successful
move emits a paired IN_MOVED_FROM and IN_MOVED_TO; deletion emits IN_DELETE.
This is an optimistic concurrency check, not a new authority or an
alternative to the ordinary POSIX rename and unlink calls.

For the Writer image the build relinks the same pinned FileBrowser with
the Syllable text and clipboard providers. The directory controller
includes the original identity in the icon data. The name field and
selection remain on the Window thread; only the Application looper
can consume the pending operation. A conflicting destination leaves
the rename prompt open. A stale selection disables confirmation and
refreshes the folder. The [file command session](evidence/syllable-work-20261227/writer-entries.json)
checks 22 more full scanouts, including a stale delete after an external
Bash overwrite, a valid removal, and readback by the console after logout.

The AppServer limits pending paint requests to five per window. Until
an event is actually sent, its damage stays pending on the layer. Paint
acknowledgments open the next batch. If a nonblocking send fails, the
main loop checks the current tree again rather than retaining stale
layer pointers. The operation session also checks the deferral counters
and window teardown. The standalone FileBrowser image does not include
the extra controls.

## Quit Review

The supervisor asks the registered editor about a Dock quit. The AEdit
window looper, which owns the buffer and save controls, checks for
edits, pending prompts and in-flight saves. It posts the decision to its
controller before painting any new prompt. The controller replies over
native IPC. The supervisor accepts a single response from the current
editor's XNU-reported PID with the matching ticket within five seconds.
Losing the request or response cannot approve a quit. A clean buffer is
held read-only for teardown, with a seven-second fallback if the quit
does not complete. This is not recovery from a crash or a VM reset.

The [logout session](evidence/syllable-work-20261227/writer-logout.json)
keeps FileBrowser watching Work, cancels once with dirty text and again
partway through entering a name, then completes the name and saves.
The third request must close the same editor normally. The serial shell
checks both lines, including the last line without a newline.

## Scope

16 flat files, at most 16 KiB each, with names up to 63 bytes. The mount
has its own fixed allocation, independent of the graphics and memfd pools.
Replacement via a temporary file needs one spare slot. A write call is
bounded to 4096 bytes. Sync completes in RAM, not on disk. No executable
files, nested directories, symlinks, mmap or metadata editing. The GUI
document and clipboard limit is smaller: 4096 bytes of validated text.
