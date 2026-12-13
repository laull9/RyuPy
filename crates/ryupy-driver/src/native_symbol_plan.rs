//! 固定的原生符号能力候选。不调用包探测器、源码委派器或 schema 2 的内建导入注册表。
use super::*;
use ryupy_mir::{LinkedProgram, NativeInterfacePolicy};
use serde_json::json;
use sha2::{Digest, Sha256};

pub(crate) fn bind(
    sess: &mut Session,
    opts: &crate::BuildOptions,
    mut linked: LinkedProgram,
) -> Result<LinkedProgram> {
    ensure!(
        cfg!(all(
            target_os = "linux",
            target_arch = "x86_64",
            target_env = "gnu"
        )),
        "内核符号实验只支持 Linux x64 glibc"
    );
    ensure!(
        sess.cpython_provider.is_none()
            && sess.cpython_provider_state.plan.is_none()
            && sess.cpython_provider_state.runtime_policy.is_none()
            && !sess.experimental_stock_module_namespaces
            && !sess.experimental_stock_thin_functions
            && !sess.require_cil_import_plan
            && !sess.omit_compiled_sources
            && !sess.fixed_binding_build
            && !sess.native_aot_package
            && !sess.experimental_package_globals
            && sess.instance_modules.is_empty()
            && sess.cpython_modules.is_empty()
            && sess.cpython_dynamic_modules.is_empty()
            && !sess.cpython_entry
            && sess.native_locales.is_none()
            && !sess.trace_product_v1,
        "内核符号实验拒绝模块委派、权威字典、虚拟源码位置或混合宿主"
    );
    ensure!(
        linked.external_provider.is_none()
            && linked.native_modules.interfaces.is_none()
            && linked.modules.iter().all(|(_, m)| !matches!(
                m.name.split('.').next(),
                Some("io" | "codecs" | "_io" | "_codecs")
            )),
        "内核符号实验：源码占用接口或重复宿主"
    );
    let info = discovery::discover(&opts.input)?;
    ensure!(
        info.source_project == "python-build-standalone"
            && info.source_build_id == "20260807"
            && info.source_url
                == "https://github.com/astral-sh/python-build-standalone/releases/tag/20260807"
            && info.version.version_str() == VERSION
            && ["_io", "_codecs"]
                .iter()
                .all(|name| info.builtin_modules.iter().any(|x| x == name)),
        "内核符号实验：需要两个真实内建和固定 PBS 3.12.13+20260807"
    );
    let root = info.distribution_root.canonicalize()?;
    native::preflight_version(&root, &info.version)?;
    ensure!(
        digest(&root.join("PYTHON.json"))?
            == "42649ae5893fbfc5dd821eec76d2cf9aa6607c4ade4bab8a25830fffbfdb8a9f"
            && digest(&root.join("bin/python3.12"))?
                == "703725ff8eb8d24d2af6c0de8664c9a6df41e7e512619fb2dd51884796f2c8c0",
        "内核符号实验：基础发行不符"
    );
    let bridge = crate::runtime::cpython_bridge_dir()?;
    let (shim, build) = shim::build_for(&root, &info.version, true)?;
    let source = Source {
        project: info.source_project,
        build_id: info.source_build_id,
        source_url: info.source_url,
        licenses: info.licenses,
    };
    sess.cpython_provider_state.plan = Some(Plan {
        version: info.version,
        root,
        source,
        bridge,
        shim,
        _shim_build: Some(build),
        modules: vec![],
        stdlib: Default::default(),
        declared: Default::default(),
        packages: Default::default(),
        payloads: vec![],
        container_transfer: ContainerTransfer::Proxy,
        delegation: Default::default(),
        dependency_report: json!({"collector":"native-symbols-only","package_collection":false}),
    });
    linked.native_modules.interfaces = Some(NativeInterfacePolicy::TextUtf8V1);
    linked.external_provider = Some(CONFIG.to_owned());
    Ok(linked)
}

pub(super) fn configure(plan: &Plan, config: &mut serde_json::Value) -> Result<()> {
    let d = &plan.delegation;
    ensure!(
        d.local_modules.is_empty()
            && d.dynamic_modules.is_empty()
            && d.local_payloads.is_empty()
            && d.entry_script.is_none()
            && d.compiled_sources.is_empty()
            && plan.modules.is_empty()
            && plan.payloads.is_empty()
            && plan.declared.is_empty()
            && plan.packages.is_empty()
            && plan.stdlib.is_empty()
            && matches!(plan.container_transfer, ContainerTransfer::Proxy),
        "内核符号实验：拒绝额外来源"
    );
    config["schema"] = json!(3);
    config["stdlib_provider"] = json!("csharp_runtime");
    config["search_paths"] = json!(["python/lib/python3.12", "python/lib/python3.12/lib-dynload"]);
    config["native_interface_policy"] = json!({
        "schema":1,"layout":"_io.TextIOWrapper","lookup":"_codecs.lookup","encoding":"utf-8",
    });
    Ok(())
}

fn digest(path: &Path) -> Result<String> {
    let mut sha = Sha256::new();
    std::io::copy(&mut std::fs::File::open(path)?, &mut sha)?;
    Ok(format!("{:x}", sha.finalize()))
}

/// 标准库主体在 Runtime，仅携带真实共享解释器及引导期编码。禁止全库、包和缓存侧载。
pub(super) const BOOT_FILES: [(&str, &str); 4] = [
    (
        "lib/libpython3.12.so.1.0",
        "3c545afc70ea7d93ba58545ec5632b1d877959932f9a4dba09c345b79c261e80",
    ),
    (
        "lib/python3.12/encodings/__init__.py",
        "78c4744d407690f321565488710b5aaf6486b5afa8d185637aa1e7633ab59cd8",
    ),
    (
        "lib/python3.12/encodings/aliases.py",
        "6fdcc49ba23a0203ae6cf28e608f8e6297d7c4d77d52e651db3cb49b9564c6d2",
    ),
    (
        "lib/python3.12/encodings/utf_8.py",
        "ba0cac060269583523ca9506473a755203037c57d466a11aa89a30a5f6756f3d",
    ),
];

pub(super) fn verify_boot(path: &Path, hash: &str) -> Result<()> {
    ensure!(
        digest(path)? == hash,
        "内核符号实验：引导输入摘要不符 {}",
        path.display()
    );
    Ok(())
}
