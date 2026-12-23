# Linux x64 / OneFile / q6 — detached SDK symbols experiment only

Run the dedicated workflow or pass `--symbol-report /outside/report.json` to the Linux ONNX gate.
The normal CLI, default archives, decoder, ownership and failure/retry behavior are unchanged.
The A archive is the stock CLI product. The B repack uses the same original app ELF, same libraries,
same SDK launcher sources, same q6 packer and the same full provider metadata. Only the proven
SDK sidecar and its exact inventory row are omitted from B. Each reconstructed compressed stream
must occur exactly once in its own final wrapper. Build/diagnostic repack times are not comparable.

Do **not** detach every `.dbg` or every unclassified file. With a fresh single-attempt build, require
the generated host identity, matching SDK native, publish and dist bytes, x64 ELF, GNU build IDs,
GNU debuglink filename and CRC, DWARF, and real address resolution. The SDK publishes the companion
using `--only-keep-debug` and `--add-gnu-debuglink` in Microsoft.NETCore.Native.targets.
The embedded application entry has already been renamed to `app`; the companion must **not**
be renamed. Export both, original inventory, generated Program.cs and provenance to a distinct
private directory. The probe resolves the same host Main by direct companion and by automatic
debuglink lookup on that exported app. The wrong-CRC negative must fail even if length is unchanged.
This verifies the generated host frame, not arbitrary Python source lines.

The developer tradeoff is real: the extracted B tree no longer has an adjacent symbol file for a
debugger. Use the retained pair for offline symbolization (`addr2line -f -e app <ELF address>`);
a live debugger needs explicit symbol setup and correct load bias. The export contains sensitive
paths and is **not uploaded**. This experiment discards the private work area at completion.
A future opt-in must atomically deliver and retain the export, including the untouched manifest,
separately from the application. The smaller artifact does not mean a smaller combined archive
plus developer kit. No equivalent behavior for automatic live symbol discovery is claimed.

ORT path/bytes, negatives, native image provenance, first result, CPU, max single-process RSS
and cleanup are required for both OneFiles. Inotify on the real A companion runs **after** the
pre-import pause through shutdown, calibrated by an intentional open/read. This is not a proof
about early startup, native crash tooling, other OSes or other applications. No hard timing gate.
