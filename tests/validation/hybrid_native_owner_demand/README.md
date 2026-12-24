# Explicit ordinary native namespace demand

This extends the isolated prior receiver proof of [bbdf](../hybrid_native_receiver/README.md) without changing its runtime transfer or CIL ABI. The flag remains off by default. A real hard ordinary source that is the actual publisher for one or more independently verified receiving sites can now consume the existing ordinary Instance profile **without a direct globals() capability**. The receiver itself needs native dynamic names because of the actual star statement, not because of a synthetic globals() call. Only actual pre-existing zero-arg direct globals demand retains that separate capability. No new static definition issuer, provider, package, relative import, relay, class, old Legacy/hard manifest or arbitrary dynamic source permission is issued.

The actual publisher proof binds the selected source parse object and each real receiving source/index/site ordinal, before deciding existing automatic/Legacy resource ownership. The existing Instance AOT validation signs the physical source anchor; linked actual ModuleIds, actual initializers, ordered spans, owner capabilities and source kind are independently checked. The already verified runtime cold execute-code receipt, native active receiver dictionary, cached completed source, ordered transfer and error-prefix/retry behavior stay unchanged. Source scan is negative uncertainty evidence, not a proof of every indirect dynamic callable. Static export modes remain on their old default paths; no default activation, original-project promotion or speed claim.

Both independent no-globals graphs use the original source bytes from the prior [diagnostic 51594983207](https://github.com/laull9/RyuPy/actions/runs/51594983207/job/159469372314): the first has a computed explicit export list and bare name reads; the second has a completed warm source with a genuinely added public key and repeated three-site imports. All eight re-used diagnostic arms below matched every individual archived source SHA-256 exactly. `source-sha256.json` records the actual physical gate source digests, not a reconstructed project. The prior default warm-key legacy runtime refusal still occurs in both real modes; it is not a new compatibility pass.

## Running the physical validation

Use the exact pinned Rust 1.99.1, .NET SDK 10.0.403 and CPython 3.9.25/3.12.13. The independent observer records actual driver role reports (including unsuccessful plans), and the public CLI is separately run/built. The checker proves actual cold owner/source execute MethodDefs and real site offsets/ordinal/context in both JIT and NativeAOT PE, actual direct-globals helper counts and the moved OneFile process with all source/build paths removed. Only real direct file CPython output/stderr/exit are the oracle.

```sh
cargo build --locked -p ryupy-cli
mkdir -p crates/ryupy-driver/examples
test ! -e crates/ryupy-driver/examples/hybrid_observer.rs
cp tests/validation/hybrid_native_owner_demand/observer.rs crates/ryupy-driver/examples/hybrid_observer.rs
cargo build --locked -p ryupy-driver --example hybrid_observer
rm crates/ryupy-driver/examples/hybrid_observer.rs
dotnet build tests/validation/foreach_pe_audit/PeAudit.csproj -c Release -o /tmp/ryupy-owner-demand-pe
python3.12 -B tests/validation/hybrid_native_owner_demand/check.py target/debug/ryupy /path/to/python3.9.25 /path/to/python3.12.13 /tmp/ryupy-owner-demand-pe/PeAudit.dll target/debug/examples/hybrid_observer
```

The permanent driver unit tests also check all four independent publisher/receiver direct-global demand combinations in the real JIT/AOT linked program; mutation of publisher kind or receiver direct-global capability is rejected. The five original runtime tests continue checking cold code replacement, stale generations, error-prefix retry, overlap and metadata.

## Exact physical receipt

Product `6594232cb1aab766350f68d822f40112935a6819` / tree `06bfdaaa1e9ffbc5c9f36ef4b5798a7c41f690f0`; [18 real graph arms](https://github.com/laull9/RyuPy/actions/runs/51598310322/job/159480488717). Five newly demonstrated explicit complete CP-equal arms plus two preserved explicit CP-equal controls; seven actual static refusals with no emitted PE/ILC; two conservative runtime guards reached under the new roles and two old runtime differences. All 18 were compared to both actual Python versions. Eleven artifacts genuinely executed after source removal and relocation; 16 new exact receiver sites per PE mode matched actual lexical byte spans, registered execute methods and owner context. The decoder reported no audit error and no mismatch. In particular the unchanged no-globals A/B entry outcomes were real `True 8` and `True B A 11`, and both had **zero** actual `CallDirectGlobals` helper calls in JIT and ILC.

| Original and additional arm | Actual JIT + moved OneFile classification | Actual direct-globals calls per PE mode | Moved executable SHA-256 |
|---|---|---:|---|
| `a_no_globals_default` | STATIC_REFUSAL | — | No PE/ILC |
| `a_no_globals_explicit` | CP_EQUAL | 0 | `75a7fe2d1404a4ff917b7f6d5a7406d38f4b4918457e3ee5620e68e859b2a13b` |
| `a_source_only_explicit` | CP_EQUAL | 1 | `d90a2b949bb40027075f0a45a710d7914e9072e2731084ba79419eab123b9106` |
| `a_receiver_only_explicit` | CP_EQUAL | 1 | `79533736b5ac2ad65003b1da3d86795d00574eeaca4bec54cadc7125d368afba` |
| `a_both_actual_globals_explicit` | CP_EQUAL | 2 | `50f2f50f2a1fc0b1253ab73b8942680b9800d7c42d486586c76e93339590d36a` |
| `b_warm_key_no_globals_default` | OLD_RUNTIME_GUARD | 0 | `7086afa9bd192f6d46c4ece78e2e2105638c854bb74a39bac38957d45d21e38f` |
| `b_warm_key_no_globals_explicit` | CP_EQUAL | 0 | `d07f2bc3d71b70c87cc86daebfee9b21024bd6131c67306add5f17a00cdd0ddb` |
| `b_both_actual_globals_explicit` | CP_EQUAL | 3 | `f966c85aed55cdfe1be3315cf62dba80583b6e6e67c170a4de6d19315120ebb2` |
| `new_publisher_late_retry` | CP_EQUAL | 2 | `17eaceb43d1802eb26b5305e5c9d8ca70b5f15196d4062f1179695c797d6eca1` |
| `new_publisher_warm_metadata` | RUNTIME_GUARD | 0 | `1c0847ed9894badd743a7ebfb8383961bbfc103bf8f4949c9f7b522819e72017` |
| `new_publisher_cache_substitution` | OLD_RUNTIME_GUARD | 0 | `2b89d7a7638241d67281457ea3d50c0fa5f90ea8736d364a4b73729bfa77f719` |
| `new_publisher_unsafe_old_value` | RUNTIME_GUARD | 0 | `8c1cd1b093deed9b944c34ad41bb5e030ab99e2913bd72ca2ffc8fa5f665bcc3` |
| `new_publisher_active_source` | STATIC_REFUSAL | — | No PE/ILC |
| `no_hard_source` | STATIC_REFUSAL | — | No PE/ILC |
| `source_without_plain_profile` | STATIC_REFUSAL | — | No PE/ILC |
| `existing_reflected_owner_default` | STATIC_REFUSAL | — | No PE/ILC |
| `existing_reflected_owner_explicit` | STATIC_REFUSAL | — | No PE/ILC |
| `static_class_consumer` | STATIC_REFUSAL | — | No PE/ILC |

The dynamic cache substitution arm stops at the existing registered sys.modules alias guard before the new star site; it does not show CPython equivalence or execution of the new helper. The no-globals default warm key arm preserves the old Legacy-star additional-public-attribute runtime refusal. Unsafe old value replacement reuses the former overlap guard. Source metadata mutation is rejected by the existing receiver runtime identity guard. The old reflection owner control actually selects an unrelated Instance owner under default, and the new explicit graph rejects that mixed ownership. Source without a real hard source or existing plain ordinary Instance precheck, active graphs, and static-class consumers are not permitted. No additional permissions for relative/package/class/relay/custom sequences or arbitrary source execution.
