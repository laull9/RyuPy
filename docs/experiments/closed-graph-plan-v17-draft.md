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

## Subsequent actual link and guarded-import evidence (still not admission)

Actual accepted narrow experiment base
`92dbd5930d6fa88e9c51559b790b2f17c1c1fb05` (tree
`0ab580ab734f74a8dd7fd3ee47aecc4acc09e877`). A test-only ephemeral compiler
observation is inserted after actual link/export validation; it deliberately
stops before code generation or NativeAOT, and does not execute any Python
source. Carrier `8c1f9db65075472ffa7fca5b8bf370582bcb20da`,
[51506010843](https://github.com/laull9/RyuPy/actions/runs/51506010843)
job 159175769481, retained own artifact 17735607430 SHA256
`78aaf576a5fdc3116b8b0bc20375d861a92fbf59778c85ecc5c911ba4162ced6`.
Official receipt-only inspection [51506578702](https://github.com/laull9/RyuPy/actions/runs/51506578702)
job 159177624678 verified source/run/artifact identity and actual MIR.
No actual executable, compatibility, or runtime root claims follow.

* Original Tomli: actual user hard nodes 5, linked function ranges
  `0..2,2..3,3..44,44..49,49..50`, all LegacySingleton,
  actual `ImportAttr=31, ImportModule=3`, class factories, closures and
  callback transfers. The original source bytes are SHA-verified at actual
  parser input. In particular `_parser.py` SHA
  `83df8435a00b4be07c768918a42bb35056a55a5a20ed3f922183232d9496aed3`
  declares keyword-only `parse_float=float` defaults on `load` and
  `loads`, with actual nested `safe_parse_float` capture and callback
  at line 686. This cannot be replaced by an unconditional builtin grant.
* Original wcwidth: actual hard nodes 7, linked function ranges
  `0..1,1..2,2..3,3..4,4..5,5..7,7..14`, all LegacySingleton,
  actual warm source pair package 1→child 6,
  `ImportAttr=18, ImportModule=3`, 6,290 MakeTuple operations for source
  data. Actual linked owner Fn12 executes both potential import sites:
  block 1 `ImportAttr("functools","lru_cache")`,
  block 4 `ImportAttr("backports.functools_lru_cache","lru_cache")`.
  Source-only exact subsequent inspection
  `8058df8431f0b0ec2da55a78e822f8765a55819f` /
  [51509026222](https://github.com/laull9/RyuPy/actions/runs/51509026222),
  job 159185683179, source SHA
  `4cbcf21f56a17440c33ce20c72a54ee14d20c8ac12c9977302c4a010fb951466`:
  **line 76 try**, line 78 functools import, **line 79 except ImportError**,
  line 82 backports fallback. The `_PY3 = sys.version_info[0] >= 3`
  assignment is later at line 85; it does not dominate the fallback. A
  fixed language-version assumption cannot eliminate this edge.
  Also actual default `unicode_version='auto'`, `lru_cache` decorations
  at lines 116/219/232 with maxsizes 1000/128/8, and line 275 external env read.
* Full original CPython colorsys source (4,062 B, SHA
  `65e3dfbf7bad61d4d7d7731a69dd7e75a347fd350d91327a51010a94e6fd2f1d`)
  copied unchanged as a real **local** hard source (not borrowing catalog
  permission). Original broad API consumer has actual generator, StarArg,
  alias and general call-value effects, so first flat direct-call slice does
  not admit it. A separate direct numeric API consumer spans two actual
  linked hard modules and nine functions, not full-library coverage.
  Original sieve/bigint source imported by separate real call entries also
  provides actual two-source linked evidence, not complex-project admission.

Actual ordinary flat module import in the sieve-linked MIR: owner 0
`ImportModule("sieve")` creates local 10, immediately `SetGlobal(7,local10)`;
actual export Global7 belongs to owner 0. `LoadName(Global7,"sieve")`
leads to the same local receiver for
`IsModule` and `CaptureModuleTarget("sieve")`, then
`DynCallMethod(captured flag, captured value, "sieve")`.
The ordinary function's actual exported Global16 and private origin Global19
are both written from the same actual `MakeFunction(Fn1)` local 11 in
owner 1's initializer. Compiler-produced input slots have an original
contiguous CLR Null reset before `ModuleExecutionSourceWithCode` and
`TracePushWithOrigin`, not arbitrary user null/deletion authority.

The first implemented source graph experiment remains intentionally flat and
acyclic, single user search root, unconditional unaliased top-level imports,
known local direct functions, Core or Core+Math existing registrar roots.
It tracks actual linked owner/ranges, qualified receiver and captured call
identity, and must establish actual fresh publication (not a stable slot
self-copy or same-name function). Unknown or conflicting identity rejects.
No package, general alias, callback, arbitrary default, or native module
registrar is granted by this first slice.

Next general package capability stage: separate explicit import/data edges
from implicit parent-path initialization and current proven warm source
pairs; verify actual `ImportAttr` target export and parent/child owner in
the resulting graph. A conditional fallback on **ImportError** requires
actual registrar/export identity, verified absence of that exception on that
real import path, and preserved exceptional flow. Neither success on observed
inputs nor a language-version constant proves that effect. If these
conditions cannot be proven, keep the unknown path conservative and refuse
strict registration (ordinary full registration remains unchanged). Known
native decorators and callback/default binding require actual value-flow,
argument and return identity and exception contracts as separate generic
capabilities. Do not encode wcwidth or Tomli names in a product rule.

### Source anchors and future exception-edge controls

Exact accepted narrow runtime source (`92dbd593...`):
`PyNativeModules.RegisterPrefix` registers functools using
`PyFunctools.CreateAttributes`; its actual dictionary includes a
`PyNativeFunctions.Create("lru_cache", ["maxsize","typed"], [128L,false],0,...)`
entry. `PyModules.RegisterNative` delegates to `RegisterNativeLazy`
with a no-op init, actual dictionary getter, and a writable setter.
`PyModules.ImportAttr` first imports the real module and uses
`PyModule.GetAttr`, catches AttributeError and can try a child before
raising an import error. `PyModule.GetAttr` consults mutable DynamicAttributes
before getter (and has special module-attribute rules). These are source
observations, not yet a proven absence of ImportError.

The next proof must distinguish a selected ordinary source export from
a same-name child and native registrar member using actual module registration
and publication identities. wcwidth's package exports a callable named
`wcwidth` while an actual child module has that name; no name-only
shortcut. Separate explicit import/data edges from implicit package-parent
initialization and use existing warm-source evidence only for the exact
proven parent/child pair. If selected registrar, successfully initialized
native dictionary, actual lru_cache export and non-mutability through all
reachable effects are established, the real ImportAttr success path may
exclude ImportError; exceptional paths are not eliminated merely because
the runtime pins Python language version or a particular workload succeeds.
Do not remove missing-backports source/MIR edge or silently grant unavailable
authority if this cannot be established.

Independent proposed controls, not yet implemented:
real known native from-import in try/except ImportError, real local
same-name source shadow with missing attribute and actual fallback,
real unregistered member or module, actual preceding module attribute/cache
mutation/escaping callback, and ordinary package child-vs-public-export
collision. For actual known decorator factories and default values,
distinguish fresh compiled function, native decorator, decorated public
wrapper, and original private callable identity. Test exact argument/default
binding and invocation/error/metadata semantics independently before
admitting lru_cache or arbitrary callbacks. Preserve ordinary default roots,
provider/resource guards and all SDK/third-party assets. This future scope
is independent of the still-pending flat graph full physical gate.

### Actual ordinary native import and callable controls (not strict admission)

On exact narrow baseline `92dbd593...`, independent test-only compiler/CLI
observations `440eee11...` / [51515230737](https://github.com/laull9/RyuPy/actions/runs/51515230737)
job 159205872272 retain actual source owner, linked MIR ImportAttr and
exception paths, all original CP3.9.25/3.12.13 stdout/stderr, JIT and relocated
directory NativeAOT loader evidence. Six equal controls:

* actual native math export (13 B), native math absent export and actual
  ImportError fallback (16 B), actual native functools decorator/default/
  cache consumer (41 B);
* real local functools shadow with missing export executes source fallback (74 B);
* real native math and functools attribute rebinding followed by from-import
  (8 and 24 B) returns replacement identity, not original registrar identity.

Two initial local math cases selected the pinned CP native builtin (13 B)
while RyuPy selected the local hard source (41/39 B). Keep this discrepancy
raw and **not an equal-owner exception oracle**. Independent pinned CP source
identity `75c3093a...` / [51516485892](https://github.com/laull9/RyuPy/actions/runs/51516485892)
job 159209921798 actually shows on both releases: math not cached before import,
present in sys.builtin_module_names, local script path correct, actual origin
built-in/no __file__/no local marker. functools is neither cached nor builtin
and the same control selects the local source. Corrected independent actual
local functools ValueError during initialization propagates through the
inner ImportError handler to the outer ValueError handler; cache/fallback
not executed. Actual dual CP/JIT/moved AOT all 44 B SHA
`0d2c5b77297a931798859d2aeba56ca317f2fc346c6105e7305f1849b64a66bc`.
CP math distribution-specific builtin precedence is separate from RyuPy
ordinary source resolver semantics. The remaining cache-alias control
(`sys.modules['math']` replacement) is explicitly refused by current
RyuPy with registered-module alias NotImplementedError, not equivalent to
the CP run.

Independent wrapper effects `3ab28ba1...` /
[51515725644](https://github.com/laull9/RyuPy/actions/runs/51515725644)
job 159207459031 and own raw receipt inspection
[51516900909](https://github.com/laull9/RyuPy/actions/runs/51516900909)
job 159211265759: real `memo.__wrapped__` reassignment leaves private
invocation target and cache intact in both CP releases and ordinary
RyuPy JIT/moved AOT (45 B; raw function called with 3 and 4, hits1 misses2).
Actual `PyLruCache` readonly `_function` is distinct from public mutable
metadata. Do not authenticate a callable by public __wrapped__.

With user-defined colliding hash/equality key, same returns 1,1,2 but pinned
dual CP observes 9 events (including final extra eq(1,2)) versus 8 in
ordinary RyuPy JIT/moved AOT; 128 versus 114 B. Official CP
`v3.9.25` and `v3.12.13` bounded lru_cache code (Modules/_functoolsmodule.c
lines 991/1011/1053 and 1007/1027/1069 respectively) does known-hash
lookup, wrapped call, lookup again, then known-hash dict insertion;
actual RyuPy Invoke performs Find, call, Find then hash-bucket Add.
This supports the inference of an insertion lookup difference, not a
language guarantee about exact callback counts. Do not insert fake equality
calls or optimize based on this small fixture. Unknown custom key hash/
equality/callback effects remain disqualifying for a future closed graph
with known native wrapper.

### Exact accepted f31: two complete original package graphs and root-sensitivity question

The independently qualified flat graph is product
`f31bd2839d4ff459a761c2fb5ec11609db220738`, tree
`e61f4fb9c3acfce7ea115dd6479318360443f476`. Its physical and
standard full gates were respectively 51511628226 and 51511684295.
This section **does not change production or claim package admission**.

New test-only carrier `ea5ffd7e5543c58e495710e7349a9091b2d3d199`
/ [51518083881](https://github.com/laull9/RyuPy/actions/runs/51518083881)
job 159215123798 used the exact f31 parent and original locked packages
and existing entries, not rewritten examples. Locked archives:
wcwidth 0.2.13 sha256 `72ea0c06399eb286d978fdedb6923a9eb47e1c486ce63e9b4e64fc18303972b5`,
entry 197 bytes sha `2c537d4bd16d4c33316a28ac74155917ee986b91ab90060bee2875b3ac0c7a55`;
Tomli 2.0.1 sha `de526c12914f0c550d15924c62d72abc48d6fe7364aa87328337a31007fe8a4f`,
entry 323 bytes sha `b3c71a8cd016775969afabb64aa9763c094cd37f9a7a575e6afa1d29f808d890`.
Official own artifact 17740332261, sha256
`47b0b53dc47cca608914aae5b3cc6211b03424cbf0f4ede9de6818226266de00`
exact read-only receipt [51518881828](https://github.com/laull9/RyuPy/actions/runs/51518881828)
job159217679333, carrier `f0eb38f73a0e1d74cdc140698b9a7faa1501b971`,
no rebuild. Raw MIR files were 3,508,681 B wcwidth
(sha `65551e69254b1a55f27d0d6355ab99b65bcc74c4948154defc8540fb202447ee`)
and 715,436 B Tomli
(sha `fc312f83aef752bbfda7abe5f868f41c7da7ce4d6d72f6f340510cb28ddefc76`).

Real wcwidth graph 7 hard owners, all LegacySingleton/LegacyDiagnostic,
14 functions, no class, source ranges [0..1,1..2,2..3,3..4,4..5,5..7,7..14],
actual warm pair parent1/child6, hard_named empty. Owner1 public
wcwidth/wcswidth exports slots22/23, owner6 slots76/95. Fn1 BB0 imports
child attributes then publishes globals22/23; Fn0 imports parent's
attributes then DynCallValue. Public name equality is not module or callable
identity. Fn12 Catch ImportError protects BB1 (actual ImportAttr
functools/lru_cache -> slot87); exceptional BB4 actual ImportAttr
backports.functools_lru_cache/lru_cache -> same slot87 with separate FinallyGuard.
BB14 actual decorator CallValue(maxsize), source MakeFunction Fn8 defaults
[Null, local], metadata, decorator CallValue(raw Fn8), publication; Fn9
also has real defaults and metadata, Fn10/11 are separately decorated.
Actual runtime op counts include ImportAttr18/ImportModule3, CallValue6,
CaptureModuleTarget13, FunctionDefaults3, FunctionMetadata6, MakeTuple6290.
These are structural MIR operation counts, not runtime invocation counts.

Real Tomli 5 hard owners, 50 functions, 5 classes, source ranges
[0..2,2..3,3..44,44..49,49..50], no warm pairs or hard_named.
Actual native imports are whole modules __future__, collections.abc, string,
types, typing, datetime, functools, re. Runtime op counts ImportAttr31 /
ImportModule3, CallValue5, CaptureModuleTarget64, FunctionDefaults28,
FunctionMetadata40, SetAttr18, actual class/cell/generator ops.
Literal from-import of a selected value, direct class/closure callbacks,
and ordinary data cannot share a single name-only proof.

**Revised conservative fallback contract:** do not eliminate the actual
ImportError fallback or require proving it dead. A known unresolved literal
import may be carried unchanged as a *recorded absent target* only when
the exact ordinary-native resolver, actual selected source graph including
all parents, candidate/unavailable catalogs, native registrar inventory,
provider and alias state prove that the target is absent, and authority
effects cannot change those facts. This preserves actual Import and
ImportAttr behavior if the branch executes. Unknown is not absent;
an external source exists under a selected root (even not yet compiled)
is unknown, not permission to assume a missing module. The native
`source_probe::runtime_modules()` uses OUT_DIR/runtime_registry.rs from the
C# literal scanner, which skips dynamic registration expressions and is
not a reachability/preprocessor proof. It may guide discovery but not
authorize absence. Verify actual fresh runtime registry identity on the
same build and all resolver/parent dimensions. Keep actual original
exception region, try/handler ordering, runtime Import/ImportAttr behavior
and normal error classes. Do not assume absence because both CP oracles
complete on this sample.

Next architecture, only after actual physical sensitivity supports it:
- Preserve the already-validated whole-module registration order and shared
  C# factories. Define registrar identity/dependency facts for whole
  registration capabilities, not a business package API whitelist.
  Eager dependencies include os -> os.path real child publication;
  collections -> collections.abc real publication; contextlib + typing
  shared origin guard; textwrap's selected actual re compile capability.
  Existing factory behavior and dictionary setters stay unchanged.
- Extend immutable owner proof with actual source ranges, package init/
  parent links, exact ImportAttr site identity and export/child publication.
  Record both normal and exceptional outcomes rather than guessing names.
- Separate ordinary values and data input (including external IO/environment)
  from module/registry authority. Analyze reachable source bodies with
  actual callable/capture/default/metadata identity, conservative data
  containment and unknown authority escape. Actual source call graph may
  include classes, closures, callbacks and decorated wrappers; the
  latter's public metadata does not authenticate its private target.
  Whole native capability effects must explicitly include potential
  module imports, registration/cache/alias/finder mutation and callback
  invocation; unknown path retains full ordinary behavior / refuses
  explicit profile, never silently grants authority. This does not create
  a sandbox or prove absence of runtime assets.
- General negative controls: same-name source shadow, absent target with
  parent namespace/non-package conflict, late external file at original
  or moved working path, unknown candidate/provider/catalog/alias mutation,
  actual module/callable escape and native factory with unknown static
  registry dependency. A runtime branch that calls a literal unresolved
  target must preserve real prior exception/handler order and exact
  default-native outcome. Existing CP equal-owner boundaries apply.

### Actual whole-registrar union physical sensitivity (not admission)

Independent test-only carrier `12e0e2e1348152fb82eed77a291ef67c7b8a655e`,
tree `facbba8027aaea046885072ed71f6bb66241707f12` direct f31,
[51518751926](https://github.com/laull9/RyuPy/actions/runs/51518751926)
job159217262347 terminal success. Production Git blobs unchanged.
Only in disposable candidate checkout, manually replace full registration
calls in RegisterBase with original whole registrar implementations:
builtins, re/textwrap, collections/abc, types, functools, contextlib/typing,
future, datetime, string, warnings, os/path. Core sys startup and SQLite
resolver, original relative factory order, real setters, SDK assets,
licenses, strict guards and ordinary PE ABI unchanged. Exact scratch diff,
runtime source and compiler-embedded runtime/actual ILC SHA saved.

| Original entry | Executable stock → scratch B | .dbg stock → scratch B | Complete dist stock → scratch B |
| -- | --: | --: | --: |
| wcwidth | 13,839,272 → 7,550,448 (−45.44%) | 20,598,952 → 10,595,144 | 35,966,665 → 19,674,032 (−45.30%) |
| Tomli | 13,045,080 → 6,772,720 (−48.08%) | 20,643,992 → 10,649,848 | 35,240,479 → 18,973,974 (−46.16%) |

Both exceed preregistered >=20% executable AND full-dist reductions.
Unchanged frozen dual CP references, actual native CLI JIT and two
moved standalone AOT runs per arm exact 8/40-byte stdout/exit0/empty stderr.
Actual compile source/build tree and reference source removed before execution;
independent original package archive extraction tree remained under separate
scratch, outside real resolver paths. Do not claim the runner held no copies
anywhere. Actual glibc loader traces no CPython/CoreCLR and TMPDIR empty.
All non-executable/debug/self-manifest sidecar paths, roles, hashes and sizes
identical; sqlite library/license checked, no compiled Python source inventory.
Linked SQLite provider count208/207→0, SQLitePCL906→10, SQLite resolver10→10
(retained InitializeState), Math67→0, resources23→0. Counts are structural,
not runtime calls. Official own receipt17740044723, SHA256
`00499dbe5478d7258578bde609dc36c2e60422dd218c5e24a95a35dc1bded310`.
This manually chosen test-only intervention is not a compiler profile,
package admission, default change, CPU/RSS claim, or true-single proof.
Material whole-application linking sensitivity warrants further general
capability/owner/effect proofs; unknown paths remain conservative.
