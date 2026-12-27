# Volatile Documents on XNU RV32

The optional `native-work` token exposes `/home/guest/Desktop/Work` only
if the parent exists and the initrd contains no entry to shadow. This is
guest RAM. **All documents disappear when QEMU exits or reboots.** The
initrd and HFS+ disk are not writable. The feature is independent of the
window server, Wayland and X11.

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

## Scope

16 flat files, at most 16 KiB each, with names up to 63 bytes. The mount
has its own fixed allocation, independent of the graphics and memfd pools.
Replacement via a temporary file needs one spare slot. A write call is
bounded to 4096 bytes. Sync completes in RAM, not on disk. No executable
files, nested directories, symlinks, mmap or metadata editing. The GUI
document and clipboard limit is smaller: 4096 bytes of validated text.
