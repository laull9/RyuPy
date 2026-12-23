# Native script entry namespace contract (not enabled)

These are real file entry points: run each as `python -BS <case>/entry.py`,
not `python -c`, `import entry`, or a `runpy` simulation. No test substitutes
a synthetic `__main__` or a hand-constructed dictionary for the process entry.

* `typed`: undemanded typed ordinary entry; do not migrate it.
* `cycle_slots`: observer imports an already-cached, partially initialized entry.
  Existing native execution passes; entry support must not regress it.
* `namespace`, `cycle`, `aliased`: the map returned by genuine globals
  must be the actual entry module dictionary. Test mutation, shadow/delete,
  identity across functions, and a builtin called by an alias.
* `metadata`, `cold_metadata`, `raw`, `reflected`: file-mode entry has no
  package, spec, or cached path, but has a loader, a real builtins module
  already cached before an explicit import, and an authoritative dictionary.
  An executable-relative virtual source name is not proof of a usable loader.
* `captured`: version split. Same-globals caller / cross-module caller / after
  restoration, respectively: CPython 3.9.25 yields TT, FF, TT, whereas 3.12.13
  yields TF, TF, TF. The common first line confirms the original module identity.
  Neither rule is interchangeable with rereading a globals key at every call.

At product `083d4c55` these are **observations, not an entry implementation**.
True native default globals still rejects before the entry body. The legacy typed
and circular-control entries already execute. Simply switching on ordinary
ModuleFile capabilities for the entry gives a wrong builtin carrier and script
metadata; the explicit stock-entry ABI requires an actual foreign provider.
Keep explicit AOT guards unchanged. A future native ABI needs an authenticated
script-entry token and deployment anchor, the actual cached empty-then-initialized
module, one globals dictionary, public builtin module and separate captured
dictionary, a real native file-loader protocol or explicit non-parity limit,
and an explicit supported Python frame semantics version. Reject unproved
builtin mutation/escape rather than returning a stale static builtin.
