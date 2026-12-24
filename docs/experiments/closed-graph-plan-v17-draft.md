# Draft evidence: hard multi-module native registration closure

**Status:** source-only design, not an accepted ADR or production change. Baseline
`a2d8d1582d8b7b70895221c136cab08f2a0d49ec`, tree
`df47e4c178cf658847b89c4adac596459f5cbf41` (v17). Inventory carrier
`f4a52c3d977862a12fd22f2a161278abe7ffe693`; Actions
[51500697269](https://github.com/laull9/RyuPy/actions/runs/51500697269),
job [159158315522](https://github.com/laull9/RyuPy/actions/runs/51500697269/job/159158315522).
This uses SHA-locked original sdist and original project sample, with existing
source-audit tools. It parses source without importing it. AST import inventory
models the driver's lexical file-first source lookup; it is **not** the
compiler's actual resolver result, final MIR graph, a proof of reachable
capabilities, or a new compatibility result. Native roots are C# registration
source candidates, not proven transitive method roots. No code, default,
asset inventory, or license policy is changed.

## Original project inventory

| Original project | Locked archive SHA256 | Source nodes / raw bytes | Native registration candidates |
|---|---|---:|---|
| Tomli 2.0.1 | `de526c12914f0c550d15924c62d72abc48d6fe7364aa87328337a31007fe8a4f` | 5 / 26,549 | `__future__, collections.abc, string, types, typing, datetime, functools, re` |
| wcwidth 0.2.13 | `72ea0c06399eb286d978fdedb6923a9eb47e1c486ce63e9b4e64fc18303972b5` | 7 / 483,839 | `__future__, os, sys, warnings, functools` |

Tomli nodes: entry `__main__` (323 B), `tomli` (396),
`tomli._parser` (22,633), `tomli._re` (2,943), `tomli._types` (254).
Actual source occurrences: entry line 9 `type(error)`; parser line 59
`__fp.read`; parser lines 644, 647, 686 and regex helper line 106
calls to parameter `parse_float`. These exercise exception/class identity,
ordinary file-like *input*, first-class functions and native callable aliases.
Neither an arbitrary callback nor its absence can be inferred from the
definition alone. The original entry uses public `loads`; a graph proof must
include bind/default argument semantics, all reachable call sites and escapes.

wcwidth nodes: entry `__main__` (197 B), package (1,076),
`wcwidth.wcwidth` (14,512), `table_vs16` (6,857),
`table_wide` (100,896), `table_zero` (359,450),
`unicode_versions` (851). Tables are source nodes, not an external resource
inventory. Actual occurrence line 275 `os.environ` is mutable external state.
Line 82 imports `backports.functools_lru_cache.lru_cache`: lexical inventory
could not resolve this potential edge. Do not delete it or assume dead fallback
from package name, modern CPython version, or a successful observed run.
Resolve actual control-flow conditions and exception effects first; until
then strict admission is unknown.

C# candidate sources include `PyNativeModules.cs` native registration sites,
`PyContextManager.cs:40` lazy typing registration, `PySystem.cs:65` sys
registration and self import at line 70. Parent modules, lazy and eager
registration, bootstrap ordering and call-time dependencies are distinct.
For example textwrap registration can require regex compile; that is not a
proof of reverse re→textwrap dependency. The audit does not establish native
dependency closure of these modules by grep.

## General plan (not a package whitelist)

1. **Identity and hard graph.** Freeze exact entry identity, compiler-resolved
   source modules/owners/path+digest, ordered search roots, native registrar ID,
   source import site, and resolved target for every possible reachable
   import. Include package ancestors, relative/from-import child candidates,
   initialization cycles, lazy imports and actual exception edges. Do not infer
   from spelling. Bind to actual resolver and final linked owner/provenance
   ranges; recheck MIR operations and literal module/attribute targets after
   transformations. Unknown owner, provider, additional source root, ambiguous
   import, mutable module table, or unresolved path is never granted authority.
   Ordinary mode retains its current initialization; explicit strict mode fails
   closed with an exact site/cause instead of partial roots.

2. **Capability and value-flow.** Use conservative interprocedural monotone
   summaries for functions and methods, not package-name handling. Track known
   plain values, modules with owner identity, known user/native callables,
   closures/captured state, unknown receiver/callee/escaped values. Track actual
   argument/default/keyword binding, return values, attribute/index storage,
   alias/rebind, callback transfer, class construction and exception edges.
   Distinguish external input (file-like/CLI/environment) from required
   *deployment* assets; I/O does not itself imply an extra installed runtime
   file. Model call-time operations requiring bundled resources/native loaders,
   unknown dynamic imports, unknown reflective/module-state observations
   separately. A callable passed to a library is not a grant of import
   authority; if escape, dynamic import or mutation cannot be excluded,
   strict closure remains unknown. Pinned known native public operations need
   actual effect contracts and sound target identity, not whole-module names.
   Unknown calls/effects conservatively join to unknown, including failures and
   finally paths. No optimistic default or profile-based pruning.

3. **Registry dependency graph.** Separate explicit native registrar IDs from
   their import names and API/member effects. Record ordered startup dependencies,
   parent/child registration, lazy load callbacks and callable references in
   runtime source plus corresponding direct MethodRefs. Close both registration
   prereqs and actual operation dependencies (including exception/type factories).
   Preserve original order/ABI and normal initialization; use static generated
   rooted methods only under proven opt-in. Do not infer ILC trimming from
   a runtime boolean. Distinguish compile-time data, required distributable SDK
   and native assets, licenses, and runtime input; no asset may be removed by
   this phase. Dynamic provider and unknown loader paths remain unresolved.

4. **Two-stage proof.** Emit a typed `ClosedGraphPlan` from actual verified
   source graph and effect summaries. Verify its identity and exact final
   linked MIR imports/effects immediately before emission; mismatch rejects
   without producing a partial strict artifact. Emit a strategy-scoped receipt
   with actual source owners/digests, resolved import sites, reachable callable
   effects, native registrar order and dependency edges, unresolved sites,
   fallback/rejection cause, and actual emitted MethodRefs. Source-only intent
   is separate from artifact evidence. Actual ILC response, native object
   relocations, final binary/debug identity, full emitted manifest and dynamic
   loader audit are independent acceptance evidence. Keep
   `dynamic_dependency_closure_complete=false` and
   `native_retention_proven=false` until their full contracts can genuinely
   be proven; this is not a security boundary or single-file admission.

## Existing v17 integration anchors (source inspection)

* `crates/ryupy-driver/src/modules.rs:34–55` retains each actual
  `SourceModule` with hard/candidate/catalog flags, resolver-selected
  `SourceKind`, lexical `resolved_source_path`, logical source,
  parsed tree and exact source text. Its path is explicitly **not**
  canonical security identity. Use the bytes consumed by parsing and the
  verified resolver owner/rules to issue the new certificate; do not trust
  mutable public `__file__` or path spelling. `:80–132` is the existing
  ordered entry/search-root and explicit include/dependency discovery boundary.
  Keep source-discovery and candidate ownership separate.
* `crates/ryupy-mir/src/mir.rs:55–82` `LinkedProgram` already contains
  `source_fn_ranges` (actual linked-unit ranges, same order as modules),
  `warm_source_pairs`, `hard_named_sources`, actual `ModuleId/FnId`,
  optional provider/candidate/locales/metadata flags, and `trace_product`
  precedent for a typed certificate whose presence is insufficient.
  `:94–119` `ModuleDef` carries actual package identity,
  location, initialization entry, execution/state capabilities and exports.
  These are sound points for cross-checking graph ownership, not by themselves
  complete effect or reachable-import evidence.
* `mir.rs:564–568` separates direct `Callee::Fn(FnId)`
  from `Callee::Runtime(RuntimeFn)`. The latter is a static ABI enum at
  `runtime_fn.rs`, not an effect proof: dynamic attribute/method/call/builtin,
  exception, and container protocol operations may invoke user behavior.
  A finite typed operation-effect table (default unknown), guarded by proven
  operands and dispatch identity, is a natural place to join effects; a broad
  allowlist of ABI names would be unsound. Indirect calls, receiver/operand
  changes, and lowered exception edges must be represented explicitly.
* The old `crates/ryupy-driver/src/native_module_requirements.rs` is a
  deliberately finite AST scan for inspect retention (its source header states
  no alias/value-flow). `crates/ryupy-mir/src/native_modules.rs` defaults to
  `inspect=true, interfaces=None`; this is not dynamic import or deployment
  closure certification. Keep the old behavior distinct from a new, explicitly
  opted-in multi-module capability certificate. Do not reinterpret an old
  `complete_graph` boolean or absent inspect marker as new admission.

These anchors are exact baseline source observations; there is still no
actual Tomli or wcwidth `ClosedGraphPlan` issuance.

## Future minimal qualification

Before implementation, collect actual compiler resolver+MIR source provenance,
source graph and effects for both original locked entries. Verify all potential
fallback edges and native registrar order, including covered exceptional paths.
If one or both fail proof, retain reason and use additional independently
chosen original natural multi-module workloads, not a case-specific whitelist.
First implementation should grow a general typed graph/effect layer while
keeping original narrow experiment independent and ordinary compilation
unchanged; no new product while its pending qualification is incomplete.

For an actual candidate, compare same exact baseline and candidate ordinary
vs explicit opt-in in dual pinned CPython (3.9.25 and 3.12.13), JIT where
applicable, and actual source-deleted relocated directory NativeAOT on qualified
RID. Preserve original public project entry/data; record raw stdout, stderr,
exit and CP version differences separately. Prove actual resolved source
owners/paths/SHA in every arm, actual protected wrapper and native MethodRefs,
ILC/object/final paired roots (not just DT_NEEDED or a symbol-name rename),
actual loader identity and full sidecar/licence inventory byte hashes.
Do not infer unused asset removability from these runs.

Required real negative controls: local or package native-name shadow,
conflicting roots/relative owner, dynamic import alias or callback escape,
module table observation/rebinding, unresolved conditional import (including
exception-driven fallback), unknown callable/effect, provider, unaccounted
resource/native library, and default mixed registration. Required positive
controls: known callable aliases and default binding with established effects,
actual ordinary file-like input (not bundled dependency), ordered package
initialization/parents with known static targets, and known native registrar
dependency. Assert rejected explicit builds do not replace old valid
deliverables; normal mode keeps full semantics and assets. Standard full checks
and the frozen project matrix also remain mandatory. No timing, RSS,
true-single, or complete-package claim follows from the inventory.
