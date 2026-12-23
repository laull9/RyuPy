# Frame completeness diagnostic only

Exact native parent 54b112074d0f90b6c465c3f5cf3be64a5bb0807a, source tree 434f35d64797478f6266ee82d53bff1deb27227d. Previous frame diagnosis
51454235065 proved native _getframe missing, traceback-only f_back/metadata still
refused, ordinary live/escaped CP identity, version-specific generator and audit.
This test-only follow-up checks a different prerequisite: **whether an existing
native active-slot chain could omit or add Python-observable activations**.
MIR build_class.rs f74d9a3aa55018ec68ef6a94a72b86de34c279db executes class body
in the enclosing function; HIR function_definition.rs 1202ee0636ce3d1d3204693cecfd3b9fe7e1defa
explicitly leaves implicit comprehensions without ordinary lexical definition.
ADR-0035 b875ff8bab361970bc30cb80bb229ae7eb1e78ff says optional guarded leaf
inlining omits frame only on pure checked arithmetic success, no Python callback.
The real emitted PE, not these source names alone, is the evidence.
A local class compile failure remains a separate actual refusal if it occurs.
No runtime or language feature is implemented by this branch.
