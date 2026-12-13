"""Compile-time binding checks only. Do not grant a new coroutine source domain.

Require the seven exact d001ea4d MIR source blobs and the pinned replacement
outputs. This checks factory-to-resume identity/transport, not arbitrary CFG
equivalence within the resume body or the execution of any application.
"""
import hashlib
import json
import os
from pathlib import Path


INPUTS = {
    "mir.rs": "d00d6504caed4c89552bc47a9d388f2f64a19255",
    "link.rs": "3c5c8d9fa0a353c3291fd9cd991038a271821515",
    "validate_generic_cores.rs": "b4579e692980cbe49b7268c8242de03b38b9a315",
    "source_provenance.rs": "547e4e85c3076117298c80873ecff3a4cd4941b5",
    "generators.rs": "c2d6cb6f6db819b0ceed4c9e5872a652ab059983",
    "generator_product.rs": "9f0863c3346eaac4aa0e77acd2a67fc928865749",
    "generator_state.rs": "559e0b4c7b73d8581b5d2b2d0a587454d682fbc3",
}
EXPECTED = {
    "mir.rs": "8d88ce94a8bca01bcebcc2c076db37bdd2f3b8825df741f384afb86fc562d19b",
    "link.rs": "3c0746e12ea14bb63f09d4d23949abf3b714ac6d61799c0b4ef543eaffebc94c",
    "validate_generic_cores.rs": "70a684ad196e2de90237251167fb5d08df1262cd17b32ee461d6585670c7dc1d",
    "source_provenance.rs": "8ac749c82f2cb803556dea374f929cc2deccc476f1c6a0623d9a6a6d3d9a929d",
    "generators.rs": "ae8f48512f4f60137409e3352d95d1b1101b5576ae6b01efd61d584e55c65c0c",
    "generator_product.rs": "5244b1cde611735900f791d6ca7f3214b1b7a20bf6baf87e127d0e700b7abc6d",
    "generator_state.rs": "96cb8e111308502d6b8d102b1a18a443da6cc3df607859877fd06f636b468b8f",
    "instance_resume.rs": "751443c1a2d28288aabeffc219720ab1430df687e17e16e6902881b2a5f5bdb6",
}
EDITS = [
    ("mir.rs", "    /// 显式候选静态薄体；真实Python形参后只接受object lease。",
     """    /// 只由真实状态机拆分签发，链接仅允许重定位；不作为公开 Python 函数。
    #[cfg(feature = "native-coroutines")]
    #[doc(hidden)]
    InstanceResume(crate::generators::instance_resume::Binding),
    /// 显式候选静态薄体；真实Python形参后只接受object lease。"""),
    ("link.rs", "                crate::FunctionCore::Ordinary => crate::FunctionCore::Ordinary,",
     """                crate::FunctionCore::Ordinary => crate::FunctionCore::Ordinary,
                #[cfg(feature = "native-coroutines")]
                crate::FunctionCore::InstanceResume(role) => {
                    crate::FunctionCore::InstanceResume(role.rebase(&fn_map, &global_map))
                }"""),
    ("validate_generic_cores.rs", "            FunctionCore::Ordinary | FunctionCore::StockThinStatic => {}",
     """            FunctionCore::Ordinary | FunctionCore::StockThinStatic => {}
            #[cfg(feature = "native-coroutines")]
            FunctionCore::InstanceResume(_) => {} // 非通用伴生，见 source_provenance。"""),
    ("source_provenance.rs", "    let has_sources = !owners.is_empty();",
     """    let has_sources = !owners.is_empty();
    #[cfg(feature = "native-coroutines")]
    if has_sources {
        crate::generators::instance_resume::validate(functions, globals, &owners, errors);
    }"""),
    ("generators.rs", "pub(crate) fn lower(",
     """#[cfg(feature = "native-coroutines")]
#[path = "instance_resume.rs"]
pub(crate) mod instance_resume;

#[cfg(feature = "native-coroutines")]
pub(crate) fn lower_planned(
    program: &mut Program,
    generators: &[FnId],
    plan: &crate::generator_product::DeferredGenerators,
) -> Vec<crate::trace_lowering::GeneratorLayout> {
    if generators.is_empty() || program.functions[program.entry].module_state.is_none() {
        return lower(program, generators, &plan.exceptions);
    }
    let source = crate::source_provenance::for_function(&program.globals, program.entry);
    let kinds: rustc_hash::FxHashMap<_, _> = plan.coroutines.iter().copied().collect();
    generators
        .iter()
        .map(|&id| {
            let role = source.map(|s| (s, kinds.get(&id).copied()));
            lower_one(program, id, &plan.exceptions, false, role)
        })
        .collect()
}

pub(crate) fn lower("""),
    ("generators.rs", "        .map(|&id| lower_one(program, id, exception_globals, product))",
     """        .map(|&id| {
            lower_one(
                program,
                id,
                exception_globals,
                product,
                #[cfg(feature = "native-coroutines")]
                None,
            )
        })"""),
    ("generators.rs", "    product: bool,\n) -> crate::trace_lowering::GeneratorLayout {",
     """    product: bool,
    #[cfg(feature = "native-coroutines")] role: Option<(GlobalId, Option<bool>)>,
) -> crate::trace_lowering::GeneratorLayout {
    #[cfg(feature = "native-coroutines")]
    let issuer = role.and_then(|(source, kind)| {
        instance_resume::Issuer::capture(&program.functions[id], id, source, kind)
    });"""),
    ("generators.rs", "    crate::class_cells::register_resume(",
     """    #[cfg(feature = "native-coroutines")]
    if let Some(issuer) = issuer {
        program.functions[resume].core = issuer.bind(resume);
    }

    crate::class_cells::register_resume("""),
    ("generator_product.rs", "        let layouts = crate::generators::lower(program, &plan.functions, &plan.exceptions);",
     """        #[cfg(feature = "native-coroutines")]
        let layouts = crate::generators::lower_planned(program, &plan.functions, &plan);
        #[cfg(not(feature = "native-coroutines"))]
        let layouts = crate::generators::lower(program, &plan.functions, &plan.exceptions);"""),
    ("generator_state.rs", "    crate::generators::lower(&mut program, &fallback, &deferred.exceptions);",
     """    #[cfg(feature = "native-coroutines")]
    crate::generators::lower_planned(&mut program, &fallback, &deferred);
    #[cfg(not(feature = "native-coroutines"))]
    crate::generators::lower(&mut program, &fallback, &deferred.exceptions);"""),
]


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    root = Path.cwd().resolve()
    require(root.parent == Path(os.environ["RUNNER_TEMP"]).resolve()
            and root.name.startswith("contract.") and not (root / ".git").exists(),
            "only run in the gate's exported tree")
    src = root / ".github/validation/instance_coroutine"
    require(Path(__file__).resolve() == src / "overlay.py", "wrong overlay")
    require(sha((src / "contract.rs").read_bytes()) ==
            "3b0ef21dcda339448a783f425c043e2a9586c992561caaaec4e1c20c80d5e97a", "contract drift")
    require(sha((root / "Cargo.lock").read_bytes()) ==
            "a2986a20c470f67170296e72c3fc4a4c0eec02d22ddb4947ae4fedccb3ad63db", "lock drift")
    mir = root / "crates/ryupy-mir/src"
    require(mir.resolve(strict=True) == mir, "symlink in target path")
    added = mir / "instance_resume.rs"
    require(not added.exists() and not added.is_symlink(), "target collision")
    bodies = {}
    for name, expected in INPUTS.items():
        path = mir / name
        require(path.is_file() and not path.is_symlink(), "not a regular file: " + name)
        data = path.read_bytes()
        require(blob(data) == expected, "input drift: " + name)
        bodies[name] = data.decode("utf-8")
    for name, anchor, replacement in EDITS:
        require(bodies[name].count(anchor) == 1, "ambiguous anchor: " + name)
        bodies[name] = bodies[name].replace(anchor, replacement)
    outputs = {name: body.encode("utf-8") for name, body in bodies.items()}
    outputs[added.name] = (src / added.name).read_bytes()
    require({name: sha(data) for name, data in outputs.items()} == EXPECTED, "output drift")
    # The entire overlay is verified before writing anything to this disposable tree.
    for name, data in outputs.items():
        (mir / name).write_bytes(data)
        require((mir / name).read_bytes() == data, "write drift: " + name)
    print(json.dumps({
        "commit": os.environ["GITHUB_SHA"],
        "scope": "test-only MIR instance resume binding and transport",
        "input_blobs": INPUTS,
        "output_blobs": {name: blob(data) for name, data in outputs.items()},
        "output_sha256": EXPECTED,
    }, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
