# Explicit ordinary native receiver star proof

This is an isolated native namespace experiment. It is **off by default**. It consumes only actual bare absolute, direct module-body star sites in a bounded graph of real ordinary hard source files. For the exact historical receiver receipt below (bbdf), the source must already qualify for the existing native ordinary direct-globals owner; the receiving module has independent site receipts, an existing ordinary Instance precheck and one actual native dictionary. Legacy entry/other normal consumers remain on their old runtime import/attribute ABI. No CPython application execution, third-party adapter, class/staticmethod or package/relative/relay authority is added. Ordinary native imports outside this new receipt and the existing default environment choices are unchanged.

The receiver proof is per parsed file/site/ordinal and actual linked ModuleId/FunctionId. AOT uses the same verified Instance executable-relative physical source locations. Emission binds both actual registered execute MethodDefs while cold. Execution requires the same active native context and ordinary completed source cache object; each site performs normal import once. Insertion order, live exact list/tuple `__all__`, implicit ordered string keys, duplicate/same-object values and late Python type/attribute failures retain actual prefix writes and fresh receiver generations. Unsafe old-value replacement, reserved metadata writes/changes, non-string namespace keys, custom export sequence/hooks, reentry, foreign/provider, ambiguous sources and static/unknown site qualifications remain deliberately outside the new contract.

The existing source scan contributes **negative uncertainty evidence**, not a proof of all arbitrary dynamic callable paths. It grants no new dynamic import/source execution. This is not an original-package or general dynamic execution compatibility claim. The later explicit publisher/receiver demand owner successor is documented in [hybrid_native_owner_demand](../hybrid_native_owner_demand/README.md); this file preserves the earlier exact receipt and classifications.

## Exact fixture gate

The checker keeps the original test source bytes in its case table. It compares the actual CPython 3.9.25 and 3.12.13 entry process stdout/stderr/exit codes, then the actual public native CLI JIT and NativeAOT/ILC OneFile. In each artifact it verifies registrations, actual cold code delegates and every receiver site span/ordinal/context call against the actual source AST. OneFile is moved, source and build directories removed, and loader traces exclude libpython/CoreCLR/hostfxr. Static rejection is not a compatibility pass; runtime refusal is not CPython-equivalence.

From repository root with pinned Rust 1.99.1 and .NET SDK 10.0.403:

```sh
cargo build --locked -p ryupy-cli
mkdir -p crates/ryupy-driver/examples
test ! -e crates/ryupy-driver/examples/hybrid_observer.rs
cp tests/validation/hybrid_native_receiver/observer.rs crates/ryupy-driver/examples/hybrid_observer.rs
cargo build --locked -p ryupy-driver --example hybrid_observer
rm crates/ryupy-driver/examples/hybrid_observer.rs
dotnet build tests/validation/foreach_pe_audit/PeAudit.csproj -c Release -o /tmp/ryupy-receiver-pe
python3.12 -B tests/validation/hybrid_native_receiver/check.py target/debug/ryupy /path/to/python3.9.25 /path/to/python3.12.13 /tmp/ryupy-receiver-pe/PeAudit.dll target/debug/examples/hybrid_observer
```

The independent observer only calls the actual driver and preserves its role report even on compilation failure. The public CLI runs/builds are independent. Driver linked mutation proof and runtime cold source/owner tests are also part of ordinary Rust/.NET regression suites.

### Verified physical receipt

Product `bbdf5353f211281d8abd63c3e6085a5c6d1f1663` / tree `345fc05d7b8c348f79c659484455cf80f997f2bc`; [actual Linux gate](https://github.com/laull9/RyuPy/actions/runs/51592235276/job/159460171581).
Original integrated v29 rejection baseline [51584339734](https://github.com/laull9/RyuPy/actions/runs/51584339734/job/159433890784). The original two star graphs, not rewritten equivalents, are now CP-equal through this explicit path; one old default named control remains CP-equal. Four explicit positive graphs, eight never-emitted static refusals, three newly reached runtime refusals, and one old runtime prelude refusal. The cache-substitution test stops at the **existing** registered sys.modules name replacement guard before the new site executes. The unsafe-old-value test stops at the reused existing overlap guard; warm metadata and non-list/tuple export lists are explicitly unsupported. No project score increase is implied.

| Original case | Actual JIT + moved OneFile classification | Moved executable SHA-256 |
|---|---|---|
| `ordered_star` | CP_EQUAL | `5a92bbfcd053ab1258abf3d87866dd19e4a824f8b2aa66a2f88c850d5bdfddd8` |
| `multi_late_retry` | CP_EQUAL | `8f5b42dee3f21675c5381cea4a21bd5bb0a09a785064825f76a959317b9e90d2` |
| `unsafe_old_value` | RUNTIME_GUARD | `37121cb571f9d6fd33eadb2b3d321e248ea41b17e644c0507b2e503382041b18` |
| `cache_substitution` | OLD_RUNTIME_GUARD | `c84a0689f6a7838327c7e6ccf83554c229b168b9236d3b095f6d4fb104873c1e` |
| `active_source` | STATIC_REFUSAL | No PE/ILC |
| `default_ordered` | STATIC_REFUSAL | No PE/ILC |
| `default_multi` | STATIC_REFUSAL | No PE/ILC |
| `default_named` | CP_EQUAL | `c3fd5a9ec40fe93243365fdbf5d82cb8ec3927c9840739865ea1c519958c8716` |
| `implicit_live_order` | CP_EQUAL | `9bbfa34b91fd7cccc103800b93e51ee5ec9bf7a48d204d2c305e77b5d6376279` |
| `two_receivers` | CP_EQUAL | `720e78bebbc1b837b801b29548653e9ff0672397f2aed600380187d9378c1cd4` |
| `warm_metadata` | RUNTIME_GUARD | `47db2012bd04b627465b34b53d972e12132ea77a3957b22e10de6eeae9f951db` |
| `string_all` | RUNTIME_GUARD | `bc44b1d80b6d288dfa7e8c9cbceb6ee82b3e9b18c4bd916c02281b55cd12a779` |
| `legacy_source` | STATIC_REFUSAL | No PE/ILC |
| `conditional_site` | STATIC_REFUSAL | No PE/ILC |
| `static_class_consumer` | STATIC_REFUSAL | No PE/ILC |
| `package_receiver` | STATIC_REFUSAL | No PE/ILC |
| `dynamic_import_candidate` | STATIC_REFUSAL | No PE/ILC |

Actual receipts include three ordered sites (first, second, first) with exact source byte spans and original failure-prefix/retry stdout; independent receiving modules have independent execute methods and live dictionaries, each site ordinal zero. The default negative cases continue the original E0100/no-PE behavior.
