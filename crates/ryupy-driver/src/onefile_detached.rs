//! Linux 独立调试套件：同一次 SDK 发布、同一 ELF 对；构建/诊断留私有区。
//! 唯一提交点是同文件系统、不覆盖的目录 rename。中断前无公开候选，中断后只有完整一套。
use super::files;
use crate::{
    Artifacts, BuildOptions, Session,
    manifest_files::{MANIFEST_NAME, plain_metadata},
};
use anyhow::{Context, Result, ensure};
use object::{Object, ObjectSection, ObjectSymbol};
use rustix::fs::{CWD, RenameFlags, renameat_with};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    fs,
    io::{Read, Write},
    os::unix::fs::{DirBuilderExt, OpenOptionsExt},
    path::Path,
    time::SystemTime,
};

const IMAGE_LIMIT: u64 = 512 << 20;

fn read(path: &Path, limit: u64) -> Result<Vec<u8>> {
    let meta = plain_metadata(path)?;
    ensure!(
        meta.is_file() && meta.len() <= limit,
        "独立符号输入类型或大小不符"
    );
    let mut data = Vec::new();
    fs::File::open(path)?
        .take(limit + 1)
        .read_to_end(&mut data)?;
    ensure!(
        data.len() as u64 == meta.len()
            && crate::manifest_files::unchanged(&meta, &plain_metadata(path)?)?,
        "独立符号输入发生变化"
    );
    Ok(data)
}

fn save(path: &Path, bytes: &[u8]) -> Result<()> {
    let mut f = fs::OpenOptions::new()
        .create_new(true)
        .mode(0o600)
        .write(true)
        .open(path)?;
    f.write_all(bytes)?;
    f.sync_all()?;
    Ok(())
}

// 仅显式独立符号档案。普通清单和用户文件不增加散列；Build ID 不是全文件校验和。
fn digest(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}

fn shell_digest(path: &Path) -> Result<String> {
    let before = plain_metadata(path)?;
    ensure!(before.is_file() && before.len() > 0, "独立外壳无效");
    let file = fs::File::open(path)?;
    ensure!(
        crate::manifest_files::unchanged(&before, &file.metadata()?)?,
        "独立外壳打开时变化"
    );
    let mut input = file.take(before.len().saturating_add(1));
    let mut hash = Sha256::new();
    let mut buf = vec![0; 64 * 1024];
    let mut size = 0;
    loop {
        let n = input.read(&mut buf)?;
        if n == 0 {
            break;
        }
        hash.update(&buf[..n]);
        size += n as u64;
    }
    ensure!(
        size == before.len() && crate::manifest_files::unchanged(&before, &plain_metadata(path)?)?,
        "独立外壳读取时变化"
    );
    Ok(format!("{:x}", hash.finalize()))
}

fn host_name(project: &str) -> Result<&str> {
    let (_, rest) = project
        .split_once("<AssemblyName>")
        .context("缺少宿主程序集")?;
    let (name, rest) = rest
        .split_once("</AssemblyName>")
        .context("宿主程序集不完整")?;
    let parts: Vec<_> = name.split('_').collect();
    ensure!(
        parts.len() == 4
            && parts[0] == "RyuPyAotHost"
            && parts[1..]
                .iter()
                .all(|s| !s.is_empty() && s.len() <= 40 && s.bytes().all(|b| b.is_ascii_digit()))
            && !rest.contains("<AssemblyName>")
            && project.contains("<PublishAot>true</PublishAot>"),
        "不是本轮生成的 SDK 宿主"
    );
    Ok(name)
}

fn validate_elf(image: &[u8], debug: &[u8], host: &str) -> Result<Value> {
    let binary = object::read::elf::ElfFile64::<object::LittleEndian>::parse(image)?;
    let side = object::read::elf::ElfFile64::<object::LittleEndian>::parse(debug)?;
    for elf in [&binary, &side] {
        ensure!(
            elf.architecture() == object::Architecture::X86_64,
            "不是 x64 ELF"
        );
    }
    let build = binary.build_id()?.context("ELF 缺 GNU Build ID")?;
    ensure!(
        (8..=64).contains(&build.len()) && side.build_id()? == Some(build),
        "符号 Build ID 不匹配"
    );
    let filename = format!("{host}.dbg");
    let (link, crc) = binary.gnu_debuglink()?.context("入口缺少 GNU debuglink")?;
    ensure!(
        link == filename.as_bytes() && crc32fast::hash(debug) == crc,
        "独立符号 GNU debuglink 名称或 CRC 不匹配"
    );
    for name in [".debug_info", ".debug_line", ".symtab"] {
        let section = side.section_by_name(name).context("缺少 SDK 调试节")?;
        ensure!(!section.data()?.is_empty(), "SDK 调试节为空");
    }
    let symbol = format!("{host}_Program__Main");
    let entry = side
        .symbols()
        .find(|s| {
            s.is_definition()
                && s.kind() == object::SymbolKind::Text
                && s.name().ok() == Some(symbol.as_str())
        })
        .context("找不到本轮 SDK 宿主 Main 调试符号")?;
    Ok(json!({
        "build_id": build.iter().map(|b| format!("{b:02x}")).collect::<String>(),
        "debuglink": filename, "crc32": format!("{crc:08x}"),
        "symbol": symbol, "address": format!("{:016x}",entry.address())
    }))
}

// 只减一条 SDK 记录。不能按后缀、未分类角色或目录层级批量排除。
fn detach_row(manifest: &mut Value, name: &str, stem: &str) -> Result<Value> {
    let rows = manifest["artifacts"]
        .as_array_mut()
        .context("缺少产物列表")?;
    ensure!(
        rows.iter()
            .any(|r| r["role"] == "native_executable" && r["relative_path"] == stem),
        "不是本轮入口"
    );
    let mut found = rows
        .iter()
        .enumerate()
        .filter(|(_, r)| r["relative_path"] == name);
    let (index, row) = found.next().context("清单缺少 SDK 符号")?;
    ensure!(
        found.next().is_none() && row["role"] == "unclassified_sidecar",
        "独立符号身份不明确"
    );
    Ok(rows.remove(index))
}

fn stage(
    artifacts: &Artifacts,
    source: &Path,
    tree: &Path,
    kit: &Path,
    stem: &str,
) -> Result<Value> {
    let attempt = artifacts.dll.parent().context("缺少本轮构建树")?;
    let aot = attempt.join("ryupy-aot-0");
    let host = aot.join("host");
    let project = read(&host.join("Host.csproj"), 1 << 20)?;
    let name = host_name(std::str::from_utf8(&project)?)?;
    let filename = format!("{name}.dbg");
    let sdk = crate::manifest_sdk::read_version(&host.join("sdk.version"))?;
    let mut manifest = files::verify_manifest(source)?;
    ensure!(
        manifest["toolchain"]["sdk_version"] == sdk,
        "内层清单与本轮 SDK 不一致"
    );
    let row = detach_row(&mut manifest, &filename, stem)?;
    files::copy_tree(source, tree)?;
    let image = read(&tree.join(stem), IMAGE_LIMIT)?;
    let debug = read(&tree.join(&filename), IMAGE_LIMIT)?;
    let elf = validate_elf(&image, &debug, name)?;
    for root in [
        host.join("bin/Release/net10.0/linux-x64/native"),
        aot.join("publish"),
    ] {
        ensure!(
            read(&root.join(name), IMAGE_LIMIT)? == image
                && read(&root.join(&filename), IMAGE_LIMIT)? == debug,
            "SDK / 发布 / 交付目录不是同一调试对"
        );
    }
    let pair = kit.join("image");
    fs::DirBuilder::new().mode(0o700).create(kit)?;
    fs::DirBuilder::new().mode(0o700).create(&pair)?;
    save(&pair.join(stem), &image)?;
    save(&pair.join(&filename), &debug)?;
    let program = crate::aot::HOST_PROGRAM.as_bytes();
    ensure!(
        read(&host.join("Program.cs"), 1 << 20)? == program,
        "调试宿主入口源码不匹配"
    );
    save(&kit.join("Program.cs"), program)?;
    let original = files::read_json(&tree.join(MANIFEST_NAME))?;
    save(&kit.join("original.json"), &original)?;
    // 原始 .dist 和 SDK linker 输入不变；只在独占构建树内精简副本。
    fs::remove_file(tree.join(&filename))?;
    let mut payload = serde_json::to_vec_pretty(&manifest)?;
    payload.push(b'\n');
    fs::write(tree.join(MANIFEST_NAME), &payload)?;
    ensure!(
        files::verify_manifest(tree)? == manifest,
        "精简归档清单复验失败"
    );
    save(&kit.join("embedded.json"), &payload)?;
    Ok(json!({
        "schema":2, "sdk":sdk, "entry":stem, "elf":elf, "detached":row,
        "sha256":{"image":digest(&image), "debug":digest(&debug),
                  "original":digest(&original), "embedded":digest(&payload)}
    }))
}

// 外壳发布可耗时较长。提交前重新检查套件文件集合、精确内容、符号链接关系。
// 私有候选不接管任何现有目录；进程在此之前中断只会留下工作树。
fn verify_kit(
    artifacts: &Artifacts,
    dist: &Path,
    candidate: &Path,
    tree: &Path,
    stem: &str,
    expected: &Value,
) -> Result<()> {
    let kit = candidate.join("symbols");
    let image = kit.join("image");
    for (dir, count) in [
        (candidate, 2),
        (&kit, 5),
        (&image, 2),
        (&candidate.join("onefile"), 1),
    ] {
        ensure!(
            plain_metadata(dir)?.is_dir() && fs::read_dir(dir)?.count() == count,
            "套件候选文件集合变化"
        );
    }
    let host = artifacts
        .dll
        .parent()
        .context("缺构建路径")?
        .join("ryupy-aot-0/host");
    let project = read(&host.join("Host.csproj"), 1 << 20)?;
    let name = host_name(std::str::from_utf8(&project)?)?;
    let debug = format!("{name}.dbg");
    let exe = read(&image.join(stem), IMAGE_LIMIT)?;
    let dbg = read(&image.join(&debug), IMAGE_LIMIT)?;
    let elf = validate_elf(&exe, &dbg, name)?;
    ensure!(
        exe == read(&tree.join(stem), IMAGE_LIMIT)?
            && dbg == read(&dist.join(&debug), IMAGE_LIMIT)?,
        "套件与入口/符号不再匹配"
    );
    let mut manifest = files::verify_manifest(dist)?;
    let row = detach_row(&mut manifest, &debug, stem)?;
    let sdk = crate::manifest_sdk::read_version(&host.join("sdk.version"))?;
    let original = files::read_json(&kit.join("original.json"))?;
    let embedded = files::read_json(&kit.join("embedded.json"))?;
    let record = json!({
        "schema":2, "sdk":sdk, "entry":stem, "elf":elf, "detached":row,
        "sha256":{"image":digest(&exe), "debug":digest(&dbg),
                  "original":digest(&original), "embedded":digest(&embedded),
                  "onefile":shell_digest(&candidate.join("onefile").join(stem))?}
    });
    ensure!(
        &record == expected
            && read(&kit.join("pair.json"), 1 << 20)? == serde_json::to_vec_pretty(expected)?
            && original == files::read_json(&dist.join(MANIFEST_NAME))?
            && embedded == files::read_json(&tree.join(MANIFEST_NAME))?
            && files::verify_manifest(tree)? == manifest
            && read(&kit.join("Program.cs"), 1 << 20)? == crate::aot::HOST_PROGRAM.as_bytes()
            && read(&host.join("Program.cs"), 1 << 20)? == crate::aot::HOST_PROGRAM.as_bytes(),
        "调试套件来源或内容变化"
    );
    Ok(())
}

fn publish(candidate: &Path, target: &Path) -> Result<()> {
    // 拒绝目录、文件、断链及提交前最后一刻出现的新目标，不提供不安全的覆盖式回退。
    renameat_with(CWD, candidate, CWD, target, RenameFlags::NOREPLACE)
        .context("独立符号套件提交失败，拒绝覆盖或非原子回退")?;
    Ok(())
}

pub(crate) fn build(sess: &mut Session, opts: &BuildOptions) -> Result<Artifacts> {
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
        ".ryupy-symbols-{}-{nonce}.build",
        std::process::id()
    ));
    fs::DirBuilder::new().mode(0o700).create(&work)?;
    let mut compile = || -> Result<Artifacts> {
        let mut inner = opts.clone();
        inner.aot = true;
        inner.out_dir = work.clone();
        let prior = std::mem::replace(&mut sess.legacy_onefile_layout, true);
        let result = crate::build_configured(sess, &inner, None, None);
        sess.legacy_onefile_layout = prior;
        let mut artifacts = result?;
        let dist = work.join(format!("{stem}.dist"));
        ensure!(
            artifacts.native_exe.as_deref() == Some(dist.join(&stem).as_path()),
            "内层入口路径不匹配"
        );
        let candidate = work.join("release");
        fs::DirBuilder::new().mode(0o700).create(&candidate)?;
        let tree = work.join("payload");
        let kit = candidate.join("symbols");
        let mut record = stage(&artifacts, &dist, &tree, &kit, &stem)?;
        let public = candidate.join("onefile");
        fs::create_dir(&public)?;
        let executable = crate::onefile::package_with_compression(
            &tree,
            &tree.join(&stem),
            &public.join(&stem),
            sess.onefile_compression,
        )?;
        ensure!(plain_metadata(&executable)?.is_file(), "单文件候选无效");
        record["sha256"]["onefile"] = Value::String(shell_digest(&executable)?);
        save(&kit.join("pair.json"), &serde_json::to_vec_pretty(&record)?)?;
        verify_kit(&artifacts, &dist, &candidate, &tree, &stem, &record)?;
        // 提交前去掉仅供打包的副本，留下完整 .build / .dist 供排障。
        fs::remove_dir_all(&tree)?;
        artifacts.native_exe = Some(target.join("onefile").join(&stem));
        artifacts.manifest = Some(target.join("symbols/embedded.json"));
        publish(&candidate, &target)?;
        Ok(artifacts)
    };
    compile().with_context(|| format!("独立套件未提交；本轮私有工作目录 {}", work.display()))
}

#[path = "standalone_detached.rs"]
mod standalone;
pub(crate) use standalone::build_standalone;

#[cfg(test)]
#[path = "onefile_detached_tests.rs"]
mod tests;
