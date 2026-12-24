//! Explicit canonical standalone debug kit.
//! Same ordinary AOT build; only the proved SDK debug row leaves a private copy.
//! Both public subdirectories appear at one non-replacing parent rename.
use super::{IMAGE_LIMIT, detach_row, digest, files, host_name, publish, read, save, validate_elf};
use crate::{Artifacts, BuildOptions, Session, application_layout, manifest_files::plain_metadata};
use anyhow::{Context, Result, ensure};
use serde_json::{Value, json};
use std::{
    fs,
    io::Write,
    os::unix::fs::{DirBuilderExt, PermissionsExt},
    path::Path,
    time::SystemTime,
};

const MANIFEST: &str = "internal/ryupy-artifact.json";

fn remove_debug_row(manifest: &mut Value, relative: &str, stem: &str) -> Result<Value> {
    let layout = &manifest["application_layout"];
    ensure!(
        layout["dependency_root"] == "internal"
            && layout["marker"] == "internal/.ryupy-layout.json"
            && layout["artifact_paths"] == "product_root"
            && relative.starts_with("internal/"),
        "独立目录符号缺真实 canonical 清单"
    );
    for (name, field) in [
        ("resources", "relative_path"),
        ("module_locations", "relative_file"),
        ("native_bindings", "relative_file"),
    ] {
        if let Some(items) = manifest.get(name) {
            ensure!(
                items
                    .as_array()
                    .context("独立目录清单额外路径记录无效")?
                    .iter()
                    .all(|r| r[field] != relative),
                "本轮 SDK 符号仍有其它资源或原生路径角色"
            );
        }
    }
    detach_row(manifest, relative, stem)
}

struct Pair {
    filename: String,
    relative: String,
    image: Vec<u8>,
    debug: Vec<u8>,
    program: Vec<u8>,
    original: Vec<u8>,
    reduced: Value,
    payload: Vec<u8>,
    record: Value,
}

fn identify(artifacts: &Artifacts, source: &Path, stem: &str) -> Result<Pair> {
    ensure!(
        artifacts.native_exe.as_deref() == Some(source.join(stem).as_path())
            && artifacts.manifest.as_deref() == Some(source.join(MANIFEST).as_path())
            && application_layout::is_canonical(source)?,
        "本轮独立目录未生成真实 canonical 入口/清单"
    );
    application_layout::verify_root(source, stem)?;
    let attempt = artifacts.dll.parent().context("缺本轮编译树")?;
    let aot = attempt.join("ryupy-aot-0");
    let host = aot.join("host");
    let project = read(&host.join("Host.csproj"), 1 << 20)?;
    let name = host_name(std::str::from_utf8(&project)?)?;
    let filename = format!("{name}.dbg");
    let relative = format!("internal/{filename}");
    let sdk = crate::manifest_sdk::read_version(&host.join("sdk.version"))?;
    let mut reduced = files::verify_manifest(source)?;
    let original = files::read_json(&source.join(MANIFEST))?;
    ensure!(
        serde_json::from_slice::<Value>(&original)? == reduced
            && reduced["toolchain"]["sdk_version"] == sdk
            && reduced["target"]["rid"] == "linux-x64",
        "本轮目录、清单、SDK 或目标不一致"
    );
    let row = remove_debug_row(&mut reduced, &relative, stem)?;
    let image = read(&source.join(stem), IMAGE_LIMIT)?;
    let debug = read(&source.join(&relative), IMAGE_LIMIT)?;
    ensure!(
        row["size"].as_u64() == Some(debug.len() as u64),
        "独立目录符号清单长度不匹配"
    );
    let elf = validate_elf(&image, &debug, name)?;
    // Canonical relocation can change the entry's bytes. Even equal stale Build ID
    // and CRC do not certify its old debug address mapping in that case.
    let native = host.join("bin/Release/net10.0/linux-x64/native");
    let published = aot.join("publish");
    ensure!(
        read(&native.join(name), IMAGE_LIMIT)? == image
            && read(&native.join(&filename), IMAGE_LIMIT)? == debug
            && read(&published.join(name), IMAGE_LIMIT)? == image
            && read(&published.join(&relative), IMAGE_LIMIT)? == debug,
        "SDK / canonical 发布 / 交付目录不是同一调试对"
    );
    let program = read(&host.join("Program.cs"), 1 << 20)?;
    ensure!(
        program == crate::aot::HOST_PROGRAM.as_bytes(),
        "调试宿主入口源码不匹配"
    );
    let mut payload = serde_json::to_vec_pretty(&reduced)?;
    payload.push(b'\n');
    let record = json!({
        "schema": 3, "delivery": "canonical-standalone",
        "sdk": sdk, "entry": stem, "runtime_directory": format!("{stem}.dist"),
        "elf": elf, "detached": row,
        "sha256": {"image": digest(&image), "debug": digest(&debug),
                   "original": digest(&original), "standalone": digest(&payload)}
    });
    Ok(Pair {
        filename,
        relative,
        image,
        debug,
        program,
        original,
        reduced,
        payload,
        record,
    })
}

fn stage(source: &Path, dist: &Path, kit: &Path, stem: &str, pair: &Pair) -> Result<()> {
    files::copy_tree(source, dist)?;
    ensure!(
        read(&dist.join(stem), IMAGE_LIMIT)? == pair.image
            && read(&dist.join(&pair.relative), IMAGE_LIMIT)? == pair.debug
            && files::read_json(&dist.join(MANIFEST))? == pair.original,
        "独立目录候选与原调试对不一致"
    );
    fs::DirBuilder::new().mode(0o700).create(kit)?;
    let image = kit.join("image");
    fs::DirBuilder::new().mode(0o700).create(&image)?;
    save(&image.join(stem), &pair.image)?;
    save(&image.join(&pair.filename), &pair.debug)?;
    save(&kit.join("Program.cs"), &pair.program)?;
    save(&kit.join("original.json"), &pair.original)?;
    save(&kit.join("standalone.json"), &pair.payload)?;
    // Only this private copy is changed. Never strip the entry or the full tree.
    fs::remove_file(dist.join(&pair.relative))?;
    let manifest_path = dist.join(MANIFEST);
    ensure!(
        plain_metadata(&manifest_path)?.is_file(),
        "精简清单不是普通文件"
    );
    let mut manifest = fs::OpenOptions::new()
        .write(true)
        .truncate(true)
        .open(manifest_path)?;
    manifest.write_all(&pair.payload)?;
    manifest.sync_all()?;
    drop(manifest);
    save(
        &kit.join("pair.json"),
        &serde_json::to_vec_pretty(&pair.record)?,
    )?;
    Ok(())
}

fn verify(
    artifacts: &Artifacts,
    source: &Path,
    candidate: &Path,
    dist: &Path,
    kit: &Path,
    stem: &str,
    expected: &Value,
) -> Result<()> {
    for (dir, count, private) in [
        (candidate, 2, true),
        (dist, 2, false),
        (kit, 5, true),
        (&kit.join("image"), 2, true),
    ] {
        let meta = plain_metadata(dir)?;
        ensure!(
            meta.is_dir()
                && fs::read_dir(dir)?.count() == count
                && (!private || meta.permissions().mode() & 0o777 == 0o700),
            "独立目录候选文件集合/权限变化"
        );
    }
    application_layout::verify_root(dist, stem)?;
    let pair = identify(artifacts, source, stem)?;
    let image = kit.join("image");
    for path in [
        image.join(stem),
        image.join(&pair.filename),
        kit.join("Program.cs"),
        kit.join("original.json"),
        kit.join("standalone.json"),
        kit.join("pair.json"),
    ] {
        let meta = plain_metadata(&path)?;
        ensure!(
            meta.is_file() && meta.permissions().mode() & 0o777 == 0o600,
            "独立目录私有符号文件权限变化"
        );
    }
    ensure!(
        &pair.record == expected
            && read(&image.join(stem), IMAGE_LIMIT)? == pair.image
            && read(&image.join(&pair.filename), IMAGE_LIMIT)? == pair.debug
            && read(&kit.join("Program.cs"), 1 << 20)? == pair.program
            && files::read_json(&kit.join("original.json"))? == pair.original
            && files::read_json(&kit.join("standalone.json"))? == pair.payload
            && read(&kit.join("pair.json"), 1 << 20)? == serde_json::to_vec_pretty(expected)?
            && files::read_json(&dist.join(MANIFEST))? == pair.payload
            && files::verify_manifest(dist)? == pair.reduced,
        "独立目录符号来源、清单或内容变化"
    );
    files::verify_single_detachment(source, dist, &pair.relative, MANIFEST)?;
    Ok(())
}

pub(crate) fn build_standalone(sess: &mut Session, opts: &BuildOptions) -> Result<Artifacts> {
    ensure!(
        opts.aot
            && !sess.detached_onefile
            && !sess.legacy_onefile_layout
            && !sess.fixed_binding_build
            && !sess.native_aot_package
            && !sess.trace_product_v1
            && sess.cpython_provider.is_none()
            && sess.cpython_provider_state.plan.is_none()
            && sess.cpython_modules.is_empty()
            && !sess.cpython_entry
            && sess.cpython_dynamic_modules.is_empty()
            && !sess.experimental_stock_thin_functions
            && !sess.experimental_stock_module_namespaces
            && sess.instance_modules.is_empty()
            && !sess.instance_direct_globals
            && !sess.instance_owned_closures
            && !sess.discover_owned_closures
            && !sess.experimental_package_globals
            && sess.distribution_metadata.is_none()
            && sess.native_locales.is_none()
            && sess.bundle_data.is_none()
            && sess.cpython_native_components.is_none()
            && !sess.strip_libpython_debug,
        "独立目录调试套件仅接受本轮显式普通原生 AOT"
    );
    #[cfg(feature = "native-forward")]
    ensure!(
        sess.frozen_forward_bank.is_none(),
        "独立目录符号不混用转发输入"
    );
    crate::aot::validate_before_build(&opts.input, true)?;
    let stem = crate::assembly_name(&opts.input);
    crate::binding_build::validate_name(&stem)?;
    fs::create_dir_all(&opts.out_dir)?;
    let root = opts.out_dir.canonicalize()?;
    let target = root.join(format!("{stem}.detached"));
    ensure!(
        !files::exists(&target)?,
        "独立套件已存在；请选择新的输出目录"
    );
    let nonce = SystemTime::now()
        .duration_since(SystemTime::UNIX_EPOCH)?
        .as_nanos();
    let work = root.join(format!(
        ".ryupy-standalone-symbols-{}-{nonce}.build",
        std::process::id()
    ));
    fs::DirBuilder::new().mode(0o700).create(&work)?;
    let mut compile = || -> Result<Artifacts> {
        let mut inner = opts.clone();
        inner.out_dir = work.clone();
        // Keep canonical true. Neither ordinary standalone nor legacy OneFile
        // is routed through a modified builder.
        let mut artifacts = crate::build_configured(sess, &inner, None, None)?;
        let folder = format!("{stem}.dist");
        let source = work.join(&folder);
        let pair = identify(&artifacts, &source, &stem)?;
        let candidate = work.join("release");
        fs::DirBuilder::new().mode(0o700).create(&candidate)?;
        let dist = candidate.join(&folder);
        let kit = candidate.join("symbols");
        stage(&source, &dist, &kit, &stem, &pair)?;
        let expected = pair.record;
        verify(
            &artifacts, &source, &candidate, &dist, &kit, &stem, &expected,
        )?;
        artifacts.native_exe = Some(target.join(&folder).join(&stem));
        artifacts.manifest = Some(target.join(&folder).join(MANIFEST));
        // Exactly one same-parent no-replace rename publishes both directories.
        publish(&candidate, &target)?;
        Ok(artifacts)
    };
    compile().with_context(|| format!("独立目录套件未提交；本轮私有工作目录 {}", work.display()))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn manifest() -> Value {
        json!({
            "application_layout": {"dependency_root": "internal", "marker": "internal/.ryupy-layout.json", "artifact_paths": "product_root"},
            "artifacts": [
                {"relative_path":"app","role":"native_executable","size":4},
                {"relative_path":"internal/sdk.dbg","role":"unclassified_sidecar","size":10},
                {"relative_path":"internal/user.dbg","role":"unclassified_sidecar","size":10},
                {"relative_path":"internal/LICENSE","role":"runtime_dependency_license","size":10}
            ]
        })
    }

    #[test]
    fn only_exact_debug_path_is_removed() {
        let mut value = manifest();
        let row = remove_debug_row(&mut value, "internal/sdk.dbg", "app").unwrap();
        assert_eq!(row["relative_path"], "internal/sdk.dbg");
        assert_eq!(value["artifacts"][1]["relative_path"], "internal/user.dbg");
        assert_eq!(value["artifacts"][2]["relative_path"], "internal/LICENSE");
        for field in ["resources", "module_locations", "native_bindings"] {
            let mut value = manifest();
            let key = if field == "resources" {
                "relative_path"
            } else {
                "relative_file"
            };
            value[field] = json!([{(key):"internal/sdk.dbg"}]);
            assert!(remove_debug_row(&mut value, "internal/sdk.dbg", "app").is_err());
        }
        let mut value = manifest();
        value["artifacts"][1]["role"] = "declared_resource".into();
        assert!(remove_debug_row(&mut value, "internal/sdk.dbg", "app").is_err());
        let mut value = manifest();
        let row = value["artifacts"][1].clone();
        value["artifacts"].as_array_mut().unwrap().push(row);
        assert!(remove_debug_row(&mut value, "internal/sdk.dbg", "app").is_err());
        assert!(remove_debug_row(&mut manifest(), "internal/sdk.dbg", "other").is_err());
    }

    #[test]
    fn selected_tree_keeps_all_other_files_and_detects_same_size_change() {
        let root = crate::test_temp::Root::new("standalone-symbol-retained");
        let source = root.join("full");
        let candidate = root.join("candidate");
        fs::create_dir_all(source.join("internal")).unwrap();
        fs::write(source.join("app"), b"real").unwrap();
        for (name, bytes) in [
            ("sdk.dbg", b"debug".as_slice()),
            ("user.dbg", b"other".as_slice()),
            ("LICENSE", b"terms".as_slice()),
            ("ryupy-artifact.json", b"old".as_slice()),
        ] {
            fs::write(source.join("internal").join(name), bytes).unwrap();
        }
        files::copy_tree(&source, &candidate).unwrap();
        fs::remove_file(candidate.join("internal/sdk.dbg")).unwrap();
        fs::write(candidate.join(MANIFEST), b"new").unwrap();
        assert!(
            files::verify_single_detachment(&source, &candidate, "internal/sdk.dbg", MANIFEST)
                .is_ok()
        );
        let other = candidate.join("internal/user.dbg");
        let modified = fs::metadata(&other).unwrap().modified().unwrap();
        fs::write(&other, b"wrong").unwrap();
        fs::OpenOptions::new()
            .write(true)
            .open(&other)
            .unwrap()
            .set_modified(modified)
            .unwrap();
        assert!(
            files::verify_single_detachment(&source, &candidate, "internal/sdk.dbg", MANIFEST)
                .is_err()
        );
        assert_eq!(
            fs::read(source.join("internal/user.dbg")).unwrap(),
            b"other"
        );
    }
}
