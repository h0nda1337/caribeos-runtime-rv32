# Syllable executable resources on XNU RV32

Run `.\testproject.ps1 -Mode resources` from the runtime checkout. It builds
the resource-capable XNU, a statically linked Syllable resource reader and a
control executable without resources. It installs them on a private copy
of the HFS+ disk; the shared image is never mounted for writing. See the
[boot records](evidence/syllable-image-resources-20261129/verification.json)
and the [FileBrowser link report](evidence/syllable-image-resources-20261129/frontier.json).

The original FileBrowser reads its toolbar from its own ELF. XNU now resolves
`/proc/self/exe` against the committed executable path, not argv, cwd or a
fixed kernel filename. This is valid on the current immutable initrd; it is
not a vnode reference that survives a future rename or unlink. Static
Syllable image ID 0 opens this file read-only; the executable-directory ID
opens its parent. Shared-library image enumeration is not implemented.

The build takes the eight PNG blobs byte-for-byte from the pinned upstream
revision. It compiles the default catalog and nine translations named by
FileBrowser's Makefile into compatible Syllable catalogs. The eighteen
entries are packaged in a read-only, non-loadable ELF section named
`.aresources`, not installed as loose guest files. Sources and binaries
from upstream are not redistributed in this evidence directory.

In each guest, original `os::File`, `Resources`, `ResStream` and `Catalog`
read the entries. The gate compares sizes and CRCs for every byte, resolves
English and Spanish titles and icon labels, checks missing-entry behavior,
and opens and destroys 32 image-owned collections with a 16-descriptor
process limit. FileBrowser's caller-owned stream stays usable separately.
Typed attributes correctly report unsupported reads and read-only writes;
there is no claim of writable files, a typed-attribute store, PNG decoding
or display. The recorded source hashes distinguish the original provider
inputs from the patched ones.

A fork inherits the image identity. Exec with a deliberately unrelated
argv[0] resolves the child to a *different*, unpacked executable; its
resource lookup must fail. The original parent remains unchanged after
wait. The guest also checks readlink truncation, stat/lstat, descriptor
flags and refusal of writable, directory and no-follow image opens.

The resource test runs on OpenSBI UP, OpenSBI SMP2 and SecureSBI SMP2.
The runner also boots the previous About graphics test on the new kernel
with SecureSBI SMP2. All 12 retained AppServer screenshots must match the
previous gate byte-for-byte, without overwriting the older graphics reports.
Building the reader is a separate success criterion from building the file
manager: `--filebrowser-resources` produces the reader, while
`--filebrowser-frontier` remains nonzero until the actual application links.
The remaining unresolved FileBrowser symbols belong to the image, toolbar
and icon/directory-view classes.
