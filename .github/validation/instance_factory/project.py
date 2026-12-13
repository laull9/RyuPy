import hashlib
import json
import os
from pathlib import Path

# Review-only projection, pinned to the 178a839b compiler inputs. No patch files.
INPUTS = {
    "crates/ryupy-cli/Cargo.toml": "3da40bab75c77d5a28ef708862d423e2c55d27c8",
    "crates/ryupy-driver/Cargo.toml": "0fe5c280a302a7ce2d880068b39b59f13b776098",
    "crates/ryupy-hir/src/lib.rs": "434cfbf8eb8c7f1905bbaca80b8380b17d781a70",
    "crates/ryupy-hir/src/instance_globals.rs": "1738f798abfa6fdc295db46d4445a3c73b054376",
    "crates/ryupy-hir/src/instance_aot.rs": "95cd007c2eaddbe41ab657df7bdf4fb71979d7f3",
    "crates/ryupy-hir/src/lower_entry.rs": "30336864cafbb76221504b282327165f5ec51cc1",
    "crates/ryupy-hir/src/lower.rs": "d64f5aedb7818081be884826969101126431b0ef",
    "crates/ryupy-driver/src/lib.rs": "8b956543bb670afc82d6b7c3de508b43f13eef22",
    "crates/ryupy-driver/src/instance_modules.rs": "3936c5d4d59cfc35eff2d98d7d90d313ab192f1a",
    "crates/ryupy-driver/src/linked_compile.rs": "cc69508339247c4ecf811010b3a1dfc9f7805a12",
    "crates/ryupy-hir/Cargo.toml": "4ee1b46ba8154fb9b317ae5efe7e1936d35fd718",
    ".github/validation/instance_coroutine/check.py": "70ce5ac17bca915bea4165b47feec6f223cfb733",
    ".github/validation/instance_coroutine/main.py": "c76fc0a0265e7801f6dae804c3ee8c4d5b8bda40",
    ".github/validation/instance_coroutine/retry.py": "8795e07102340b710142166064cbf927c192dc83",
    ".github/validation/instance_coroutine/subject.py": "725eadcf5c21e8667ad4de3f3bac6e638f836815",
    ".github/validation/instance_coroutine/keeper.py": "ef48ad4afb42840922eac539cf7c782419c99e51",
    "tests/aot/coroutine_super/pause.py": "44ae99b15a8b46dfe5852d8716abf580c1a087b9",
    "Cargo.lock": "04e25e11437942680d3ca8e138245d0c5a3ee3f7"
}
EXPECTED = {
    "crates/ryupy-cli/Cargo.toml": "647fe7beeabe97f6a9389943b4ff6959b16890d75d725da116585ff4d36e105f",
    "crates/ryupy-driver/Cargo.toml": "be78a0ed8d720d38f83c055352904447c8f24be000ea4216f945af42be5d6074",
    "crates/ryupy-driver/src/instance_modules.rs": "8e6db0adbbc0630ae9dd73ba1be1010e799ecea0342ebc44525b89dd3da1ccf1",
    "crates/ryupy-driver/src/lib.rs": "b667172a2017b083cbf9e9d2cb3cfcb2d744b15eb3482758025724770ac5e9cd",
    "crates/ryupy-driver/src/linked_compile.rs": "20c2f7c475f6d42d624c1fbda6332c84528848763b397f6140571294dd2fe8e8",
    "crates/ryupy-driver/src/module_factory.rs": "41935fa00cf50f6afccce04d1327866dbbe77ad56c2b1bcf04d6cd11ec8e3deb",
    "crates/ryupy-driver/src/module_factory_tests.rs": "b07e63e4d7af2b4e3cb7637222410c43f0b282083edb0939b7b1929b5b496e75",
    "crates/ryupy-hir/Cargo.toml": "824675630c1c8a3a2fb2a2db5a0999546e48934e7473a2694194b7bca20dac24",
    "crates/ryupy-hir/src/instance_aot.rs": "4b673e1d1495b6bc495793cb7c8a526b466111c141f4c46522f4a31af0c75a89",
    "crates/ryupy-hir/src/instance_factory.rs": "39932ccac25bd0ef49979e487d5ebf9799f51c45fa5b685751184e2893b9993e",
    "crates/ryupy-hir/src/instance_globals.rs": "15fdec126932e617ecd660cf91e40c6293d7b194daf67318de0d994f9def8272",
    "crates/ryupy-hir/src/lib.rs": "a9a76571789c9cf4067e93b1d7ff564c7e71ba9bf3e335a68907ff8ed32555ae",
    "crates/ryupy-hir/src/lower.rs": "b45e609f676e2e2f68adfcc44227d49640f2ae80fc153d619041bea5033311f9",
    "crates/ryupy-hir/src/lower_entry.rs": "0c958ebd0bef949b923957ff2ec7ec2a0f8a80171efd20039a4c7dd03cab7772"
}
EDITS = [
    ("crates/ryupy-cli/Cargo.toml",
     "native-coroutines = [",
     "native-instance-factory = [\"native-coroutines\", \"ryupy-driver/native-instance-factory\"]\nnative-coroutines = ["),
    ("crates/ryupy-driver/Cargo.toml",
     "native-coroutines = [",
     "native-instance-factory = [\"native-coroutines\", \"ryupy-hir/native-instance-factory\"]\nnative-coroutines = ["),
    ("crates/ryupy-hir/src/lib.rs",
     "mod instance_globals;",
     "#[doc(hidden)]\npub mod instance_factory;\nmod instance_globals;"),
    ("crates/ryupy-hir/src/lib.rs",
     "    validate_instance_aot_inspect_profile,",
     "    validate_instance_aot_inspect_profile, validate_instance_factory_aot,"),
    ("crates/ryupy-hir/src/instance_globals.rs",
     "validate_profile(body, file, capabilities, false)",
     "validate_profile(body, file, capabilities, false, None)"),
    ("crates/ryupy-hir/src/instance_globals.rs",
     "    ordinary: bool,\n)",
     "    ordinary: bool,\n    direct: Option<crate::instance_factory::Site<'_>>,\n)"),
    ("crates/ryupy-hir/src/instance_globals.rs",
     "    let mut check = Check {",
     "    let mut check = Check {\n        direct: direct.filter(|_| ordinary && capabilities == ryupy_base::InstanceCapabilities {\n            aot_class_guards: capabilities.aot_class_guards,\n            ordinary_name_handlers: true,\n            relative_from_import: true,\n            ..Default::default()\n        }),"),
    ("crates/ryupy-hir/src/instance_globals.rs",
     "struct Check {",
     "struct Check<'s> {\n    direct: Option<crate::instance_factory::Site<'s>>,"),
    ("crates/ryupy-hir/src/instance_globals.rs",
     "impl Check {",
     "impl Check<'_> {"),
    ("crates/ryupy-hir/src/instance_globals.rs",
     "Visitor<'a> for Check {",
     "Visitor<'a> for Check<'_> {"),
    ("crates/ryupy-hir/src/instance_globals.rs",
     "                    && !coroutine_method\n",
     "                    && !coroutine_method\n                    && !self.direct.is_some_and(|site| std::ptr::eq(site.0, def))\n"),
    ("crates/ryupy-hir/src/instance_aot.rs",
     "validate_profile(parsed, direct_globals, false)",
     "validate_profile(parsed, direct_globals, false, None)"),
    ("crates/ryupy-hir/src/instance_aot.rs",
     "validate_profile(parsed, direct_globals, true)",
     "validate_profile(parsed, direct_globals, true, None)"),
    ("crates/ryupy-hir/src/instance_aot.rs",
     "fn validate_profile(\n",
     "\n#[doc(hidden)]\npub fn validate_instance_factory_aot(\n    parsed: &ParsedModule,\n    site: crate::instance_factory::Site<'_>,\n) -> Vec<Diagnostic> {\n    validate_profile(parsed, false, false, Some(site))\n}\n\nfn validate_profile(\n"),
    ("crates/ryupy-hir/src/instance_aot.rs",
     "    introspection_profile: bool,\n)",
     "    introspection_profile: bool,\n    direct: Option<crate::instance_factory::Site<'_>>,\n)"),
    ("crates/ryupy-hir/src/instance_aot.rs",
     "        !introspection_profile,\n",
     "        !introspection_profile,\n        direct,\n"),
    ("crates/ryupy-hir/src/lower_entry.rs",
     "use super::{Diagnostic, Module, ModuleInfo, ParsedModule, lower_with_sites};",
     "use super::{Diagnostic, Module, ModuleInfo, ParsedModule};"),
    ("crates/ryupy-hir/src/lower_entry.rs",
     "/// 降级整个模块。",
     "pub fn lower_with_sites(\n    #[cfg(feature = \"native-forward\")] forward_sites: Option<ForwardSites>,\n    parsed: &ParsedModule,\n    info: &ModuleInfo,\n    source: &str,\n    native_exceptions: &[&str],\n    leaves: &crate::legacy_star::Leaves,\n    package_key_guards: bool,\n) -> (Module, Vec<Diagnostic>) {\n    super::lower_with_factory(\n        None,\n        #[cfg(feature = \"native-forward\")]\n        forward_sites,\n        parsed,\n        info,\n        source,\n        native_exceptions,\n        leaves,\n        package_key_guards,\n    )\n}\n\n/// 降级整个模块。"),
    ("crates/ryupy-hir/src/lower_entry.rs",
     "pub(super) fn reject_instance_profile(\n",
     "pub(super) fn reject_instance_profile(\n    direct: Option<crate::instance_factory::Site<'_>>,\n"),
    ("crates/ryupy-hir/src/lower_entry.rs",
     "                !info.foreign_class_construction && !info.introspection_profile,\n",
     "                !info.foreign_class_construction && !info.introspection_profile,\n                direct,\n"),
    ("crates/ryupy-hir/src/lower.rs",
     "lower_module_with_native_exceptions, lower_module_with_stars,",
     "lower_module_with_native_exceptions, lower_module_with_stars,\n    lower_with_sites,"),
    ("crates/ryupy-hir/src/lower.rs",
     "pub fn lower_with_sites(\n",
     "#[doc(hidden)]\n#[allow(clippy::too_many_arguments)]\npub fn lower_with_factory(\n    direct: Option<crate::instance_factory::Site<'_>>,\n"),
    ("crates/ryupy-hir/src/lower.rs",
     "entry::reject_instance_profile(parsed, info, source, native_exceptions)",
     "entry::reject_instance_profile(direct, parsed, info, source, native_exceptions)"),
    ("crates/ryupy-driver/src/lib.rs",
     "mod instance_modules;",
     "#[cfg(feature = \"native-instance-factory\")]\nmod module_factory;\nmod instance_modules;"),
    ("crates/ryupy-driver/src/lib.rs",
     "    let (hir, diags) = ryupy_hir::lower::lower_with_sites(",
     "    let (hir, diags) = ryupy_hir::lower::lower_with_factory(\n        direct,"),
    ("crates/ryupy-driver/src/instance_modules.rs",
     "            let validation = if sess.experimental_stock_module_namespaces {",
     "            #[cfg(feature = \"native-instance-factory\")]\n            let direct = crate::module_factory::select(sess, source);\n            #[cfg(not(feature = \"native-instance-factory\"))]\n            let direct = None;\n            let validation = if let Some(site) = direct {\n                ryupy_hir::validate_instance_factory_aot(&source.parsed, site)\n            } else if sess.experimental_stock_module_namespaces {"),
    ("crates/ryupy-driver/src/linked_compile.rs",
     "    let mut mapping = vec![None; sources.len()];",
     "    #[cfg(feature = \"native-instance-factory\")]\n    let mut registrations = Vec::new();\n    let mut mapping = vec![None; sources.len()];"),
    ("crates/ryupy-driver/src/linked_compile.rs",
     "        units.push((\n",
     "        #[cfg(feature = \"native-instance-factory\")]\n        if let Some(site) = direct {\n            anyhow::ensure!(!automatic && !is_delegated_entry && index != entry_index);\n            let record = module_factory::Record::new(\n                site, module, units.len(), plan.capabilities, &location, aot_locations,\n                resource_plan.as_ref().and_then(|p| p.module_location(index as u32)),\n            )?;\n            record.check(&program.functions[program.entry], program.entry,\n                program.functions.iter(), |id| ryupy_mir::source_provenance::for_function(&program.globals, id))?;\n            registrations.push(record);\n        }\n        units.push((\n"),
    ("crates/ryupy-driver/src/linked_compile.rs",
     "    check_linked_exports(sess, &linked, entry_file)?;\n",
     "    check_linked_exports(sess, &linked, entry_file)?;\n    #[cfg(feature = \"native-instance-factory\")]\n    for record in &registrations {\n        record.linked(&linked)?;\n    }\n"),
    ("crates/ryupy-hir/Cargo.toml",
     "native-coroutines = []",
     "native-instance-factory = [\"native-coroutines\"]\nnative-coroutines = []"),
    ("crates/ryupy-driver/src/lib.rs",
     "(plan, leaves, package_key_guards): (",
     "(plan, leaves, package_key_guards, direct): ("),
    ("crates/ryupy-driver/src/lib.rs",
     "        &ryupy_hir::legacy_star::Leaves,\n        bool,",
     "        &ryupy_hir::legacy_star::Leaves,\n        bool,\n        Option<ryupy_hir::instance_factory::Site<'_>>,"),
    ("crates/ryupy-driver/src/linked_compile.rs",
     "        let compiled = if is_delegated_entry {",
     "        #[cfg(feature = \"native-instance-factory\")]\n        let direct = if automatic || is_delegated_entry || index == entry_index {\n            None\n        } else {\n            module_factory::admit(sess, module, &plan)\n        };\n        #[cfg(not(feature = \"native-instance-factory\"))]\n        let direct = None;\n        let compiled = if is_delegated_entry {"),
    ("crates/ryupy-driver/src/linked_compile.rs",
     "(&plan, &Default::default(), false),",
     "(&plan, &Default::default(), false, None),"),
    ("crates/ryupy-driver/src/linked_compile.rs",
     "                        stars.package_key_guards(module),",
     "                        stars.package_key_guards(module),\n                        direct,"),
    ("crates/ryupy-driver/src/linked_compile.rs",
     "            if sess.experimental_stock_module_namespaces || (automatic && selected.contains(&index))",
     "            if direct.is_some() || sess.experimental_stock_module_namespaces\n                || (automatic && selected.contains(&index))"),
]


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def main():
    root = Path.cwd().resolve()
    folder = root / ".github/validation/instance_factory"
    require(root.parent == Path(os.environ["RUNNER_TEMP"]).resolve()
            and root.name.startswith("factory.") and not (root / ".git").exists()
            and Path(__file__).resolve() == folder / "project.py", "not an exported tree")
    bodies = {}
    for name, sha in INPUTS.items():
        path = root / name
        require(path.is_file() and path.resolve() == path, "not regular: " + name)
        data = path.read_bytes()
        require(blob(data) == sha, "source drift: " + name)
        if name in EXPECTED:
            bodies[name] = data.decode()
    for name, key, projection in EDITS:
        require(bodies[name].count(key) == 1, "ambiguous: " + name)
        bodies[name] = bodies[name].replace(key, projection)
    for name in EXPECTED.keys() - INPUTS.keys():
        path = root / name
        require(not path.exists() and path.resolve() == path, "collision: " + name)
        item = folder / path.name
        require(item.resolve(strict=True) == item, "invalid source: " + name)
        bodies[name] = item.read_bytes().decode()
    outputs = {name: body.encode() for name, body in bodies.items()}
    require({n: hashlib.sha256(b).hexdigest() for n, b in outputs.items()} == EXPECTED,
            "output drift")
    for name, data in outputs.items():
        p = root / name
        p.write_bytes(data)
        require(p.read_bytes() == data, "write drift: " + name)
    print(json.dumps({"commit": os.environ["GITHUB_SHA"], "input_blobs": INPUTS,
                      "test_only": True, "outputs": EXPECTED}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
