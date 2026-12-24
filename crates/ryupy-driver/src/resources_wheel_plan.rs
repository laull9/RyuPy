//! 仅依据实际硬源码、完整原档与同根安装库存签发旧 ResourcePlan。
use super::*;

pub(super) fn verify_resolution(
    roots: &[PathBuf],
    root_index: usize,
    module: &str,
    expected: &Path,
) -> Result<()> {
    let selected = roots.get(root_index).context("wheel -I 索引越界")?;
    for (index, root) in roots.iter().enumerate() {
        if index == root_index {
            ensure!(
                resolve_in(std::slice::from_ref(root), module)
                    .is_some_and(|(path, kind)| path == expected && kind == SourceKind::Package),
                "wheel 选定根不再解析真实普通包"
            );
        } else {
            ensure!(
                !crate::modules::source_evidence(std::slice::from_ref(root), module),
                "wheel 其它真实根含同名来源或遮蔽：{module}"
            );
        }
    }
    ensure!(
        resolve_in(roots, module).is_some_and(|(path, kind)| path.starts_with(selected)
            && path == expected
            && kind == SourceKind::Package),
        "wheel 真实源码解析身份不符"
    );
    Ok(())
}

fn license_text(bytes: &[u8]) -> Result<()> {
    let text = std::str::from_utf8(bytes).context("wheel 自动附带许可不是UTF8普通文本")?;
    ensure!(
        text.chars().any(|c| !c.is_whitespace())
            && text
                .chars()
                .all(|c| !c.is_control() || matches!(c, '\t' | '\r' | '\n')),
        "wheel 自动附带许可不是非空普通文本"
    );
    Ok(())
}

fn installer_extra(
    path: &str,
    bytes: &[u8],
    mode: u32,
    dist: &str,
    archive: &archive::Archive,
) -> Result<()> {
    if let Some(tail) = path.strip_prefix(&format!("{dist}/")) {
        ensure!(
            mode & 0o7111 == 0 && bytes.len() as u64 <= META_LIMIT,
            "wheel 安装器元数据权限或长度无效"
        );
        match tail {
            "INSTALLER" => ensure!(
                matches!(bytes, b"uv" | b"uv\n" | b"pip" | b"pip\n"),
                "wheel 安装器身份未证明"
            ),
            "REQUESTED" => ensure!(bytes.is_empty(), "wheel 安装器 REQUESTED 不是空标记"),
            "direct_url.json" | "uv_cache.json" => ensure!(
                serde_json::from_slice::<serde_json::Value>(bytes)?.is_object(),
                "wheel 安装器JSON无效"
            ),
            _ => anyhow::bail!("wheel 安装器额外元数据未证明：{path}"),
        }
    } else if let Some(script) = path.strip_prefix("bin/") {
        ensure!(
            !script.contains('/')
                && bytes.len() as u64 <= META_LIMIT
                && bytes.starts_with(b"#!")
                && mode & 0o111 != 0,
            "wheel 安装器额外脚本未证明"
        );
        let table = archive
            .members
            .get(&format!("{dist}/entry_points.txt"))
            .context("wheel 安装器脚本未在原档声明")?;
        let text = std::str::from_utf8(&table.bytes)?;
        let mut console = false;
        let mut matches = 0;
        for line in text.lines().map(str::trim) {
            if line.starts_with('[') {
                console = line == "[console_scripts]" || line == "[gui_scripts]";
            } else if console
                && let Some((name, body)) = line.split_once('=')
                && name.trim() == script
                && !body.trim().is_empty()
            {
                matches += 1;
            }
        }
        ensure!(matches == 1, "wheel 安装器脚本无唯一原档声明");
    } else {
        anyhow::bail!("wheel 安装器额外文件未证明：{path}");
    }
    Ok(())
}

pub(crate) fn read(
    request: &Path,
    sources: &[SourceModule],
    roots: &[PathBuf],
    include: &[String],
) -> Result<ResourcePlan> {
    let request = std::path::absolute(request)?;
    let (raw, request_evidence) = read_plain(&request, META_LIMIT)?;
    let input: WheelRequest =
        serde_json::from_slice(&raw).context("wheel 资源请求不是schema2 JSON")?;
    ensure!(
        input.schema_version == 2 && !input.anchors.is_empty() && input.anchors.len() <= 256,
        "wheel 资源版本或显式anchor数量无效"
    );
    let roots = roots
        .iter()
        .map(|root| lexical_root(root))
        .collect::<Result<Vec<_>>>()?;
    ensure!(
        roots.len() <= 256 && roots.iter().collect::<BTreeSet<_>>().len() == roots.len(),
        "wheel -I 根重复或超限"
    );
    #[cfg(target_os = "macos")]
    let root_ids = {
        let ids = roots
            .iter()
            .map(|path| root_identity(path))
            .collect::<Result<Vec<_>>>()?;
        ensure!(
            ids.iter().copied().collect::<BTreeSet<_>>().len() == ids.len(),
            "wheel macOS 真实根目录互为别名"
        );
        ids
    };
    let root_index = input
        .wheel
        .search_root_index
        .checked_add(1)
        .context("wheel -I 索引溢出")?;
    let root = roots.get(root_index).context("wheel -I 索引越界")?.clone();
    paths::portable(&input.wheel.archive)?;
    paths::portable(&input.wheel.dist_info)?;
    let archive_path = request
        .parent()
        .context("wheel 请求缺父目录")?
        .join(&input.wheel.archive);
    let archive_name = archive_path
        .file_name()
        .and_then(|v| v.to_str())
        .context("wheel 档案名不是UTF8")?
        .to_owned();
    let (archive_bytes, archive_evidence) = read_plain(&archive_path, FILE_LIMIT)?;
    ensure!(
        archive_evidence.digest == input.wheel.archive_sha256,
        "wheel 原档实际SHA256不符"
    );
    let dist_info = input.wheel.dist_info;
    let archive = archive::read(&archive_bytes, &archive_name, &dist_info)?;
    let dist_infos = inventory(&root)?;
    ensure!(
        dist_infos.contains(&dist_info),
        "wheel 同根安装dist-info缺失"
    );
    let mut evidence = BTreeMap::new();
    remember(&mut evidence, request_evidence)?;
    remember(&mut evidence, archive_evidence)?;
    let mut owners: BTreeMap<String, String> = BTreeMap::new();
    let mut installed: Option<Records> = None;
    for dist in &dist_infos {
        let own = format!("{dist}/RECORD");
        let (bytes, proof) = read_plain(&root.join(&own), META_LIMIT)?;
        let records = parse_records(&bytes, &own)?;
        for path in records.keys() {
            let folded = path.to_ascii_lowercase();
            if let Some(previous) = owners.insert(folded, dist.clone()) {
                anyhow::bail!("wheel 同根安装多重文件归属: {previous}, {dist}, {path}");
            }
        }
        remember(&mut evidence, proof)?;
        if dist == &dist_info {
            installed = Some(records);
        }
    }
    let installed = installed.context("wheel 实际安装RECORD缺失")?;
    let mut total = 0_u64;
    let mut installed_proofs = BTreeMap::new();
    for (path, record) in &installed {
        let (bytes, proof) = read_plain(&root.join(path), FILE_LIMIT)?;
        total = total
            .checked_add(proof.size)
            .context("wheel 安装总量溢出")?;
        ensure!(total <= TOTAL_LIMIT, "wheel 安装字节总量超限");
        if path != &archive.record_path {
            record.verify(path, &bytes)?;
            if let Some(member) = archive.members.get(path) {
                ensure!(
                    bytes == member.bytes && archive.records.get(path) == Some(record),
                    "wheel 安装成员不是同一原档字节：{path}"
                );
            } else {
                installer_extra(path, &bytes, proof.mode, &dist_info, &archive)?;
            }
        }
        remember(&mut evidence, proof.clone())?;
        installed_proofs.insert(path.clone(), proof);
    }
    ensure!(
        archive
            .records
            .keys()
            .all(|path| installed.contains_key(path)),
        "wheel 安装库存漏原档成员"
    );
    let mut proof = WheelProof {
        root: root.clone(),
        roots,
        #[cfg(target_os = "macos")]
        root_ids,
        root_index,
        dist_info: dist_info.clone(),
        archive_name,
        archive_sha: input.wheel.archive_sha256,
        archive_record_sha: sha(&archive.members[&archive.record_path].bytes),
        installed_record_sha: installed_proofs[&archive.record_path].digest.clone(),
        archive_rows: archive.records.len(),
        installed_rows: installed.len(),
        name: archive.metadata_name,
        version: archive.version,
        tags: archive.tags,
        dist_infos,
        evidence,
        prefixes: BTreeMap::new(),
        sources: BTreeMap::new(),
        data: BTreeMap::new(),
        notices: Vec::new(),
    };
    let mut requested = BTreeMap::<String, Vec<String>>::new();
    let mut anchor_names = BTreeSet::new();
    for anchor in &input.anchors {
        ensure!(
            include.iter().any(|name| name == &anchor.module) && !anchor.byte_data_files.is_empty(),
            "wheel anchor 必须是真实显式include的非空精确数据列表"
        );
        ensure!(
            anchor_names.insert(anchor.module.clone()),
            "wheel anchor 重复"
        );
    }
    for anchor in input.anchors {
        let prefix = anchor.module.replace('.', "/");
        paths::portable(&prefix)?;
        let prefix_slash = format!("{prefix}/");
        ensure!(
            !anchor_names.iter().any(|name| name
                .strip_prefix(&anchor.module)
                .is_some_and(|tail| tail.starts_with('.'))),
            "wheel anchor 不允许重叠"
        );
        let original: BTreeSet<_> = archive
            .records
            .keys()
            .filter(|path| path.starts_with(&prefix_slash))
            .cloned()
            .collect();
        ensure!(
            !original.is_empty() && prefix_files(&root, &prefix)? == original,
            "wheel anchor实际包目录与原档完整成员不符"
        );
        proof.prefixes.insert(prefix.clone(), original);
        let parents = crate::modules::package_prefixes(&anchor.module);
        let mut anchor_id = None;
        for name in parents.iter().chain(std::iter::once(&anchor.module)) {
            let (index, source) = sources
                .iter()
                .enumerate()
                .find(|(_, source)| &source.name == name)
                .context("wheel anchor/父包不是实际编译源码")?;
            ensure!(
                source.hard
                    && !source.candidate
                    && source.catalog.is_none()
                    && source.resource_discovery.is_none()
                    && source.kind == SourceKind::Package,
                "wheel anchor/父包不是实际普通硬源码"
            );
            let record_path = format!("{}/__init__.py", name.replace('.', "/"));
            let path = root.join(&record_path);
            ensure!(
                source.resolved_source_path == path,
                "wheel 实际编译源码不来自选定安装根"
            );
            verify_resolution(&proof.roots, proof.root_index, name, &path)?;
            let member = archive
                .members
                .get(&record_path)
                .context("wheel 原档无实际编译源码")?;
            let source_evidence = installed_proofs
                .get(&record_path)
                .context("wheel 编译源码未登记安装")
                .cloned()?;
            ensure!(
                member.bytes == source.text.as_bytes(),
                "wheel 实际编译文本不等于原档安装字节"
            );
            let module_id = u32::try_from(index)?;
            proof.sources.insert(
                module_id,
                SourceProof {
                    module_id,
                    module_name: name.clone(),
                    logical_source: source.logical_source.clone(),
                    record_path,
                    evidence: source_evidence,
                },
            );
            requested.entry(name.clone()).or_default();
            if name == &anchor.module {
                anchor_id = Some((module_id, source.logical_source.clone()));
            }
        }
        let (module_id, logical_source) = anchor_id.context("wheel anchor实际ID缺失")?;
        let logical_parent = logical_source
            .rsplit_once('/')
            .context("wheel anchor逻辑路径无父级")?
            .0;
        for file in anchor.byte_data_files {
            paths::portable(&file)?;
            let record_path = format!("{prefix}/{file}");
            let member = archive
                .members
                .get(&record_path)
                .context("wheel 精确数据路径未登记原档")?;
            let actual = installed_proofs
                .get(&record_path)
                .context("wheel 精确数据路径未登记安装")?;
            byte_data(&record_path, &member.bytes, member.mode, actual.mode)?;
            let target = format!("{}{logical_parent}/{file}", super::super::PREFIX);
            ensure!(
                proof
                    .data
                    .insert(
                        target,
                        DataProof {
                            module_id,
                            record_path,
                            evidence: actual.clone(),
                        }
                    )
                    .is_none(),
                "wheel 精确数据目标重复"
            );
            requested
                .get_mut(&anchor.module)
                .context("wheel 未登记anchor")?
                .push(file);
            ensure!(proof.data.len() <= 1024, "wheel 精确数据项过多");
        }
    }
    let meta = [
        format!("{dist_info}/METADATA"),
        format!("{dist_info}/WHEEL"),
    ];
    for (path, role) in meta
        .iter()
        .map(|p| (p, "wheel_metadata"))
        .chain(archive.licenses.iter().map(|p| (p, "wheel_license")))
    {
        let member = archive
            .members
            .get(path)
            .context("wheel 许可/元数据缺原档成员")?;
        let actual = installed_proofs
            .get(path)
            .context("wheel 许可/元数据缺安装成员")?;
        byte_data(path, &member.bytes, member.mode, actual.mode)?;
        if role == "wheel_license" {
            license_text(&member.bytes)?;
        }
        let tail = path
            .strip_prefix(&format!("{dist_info}/"))
            .context("wheel 许可/元数据未属原发行")?;
        let target = format!("wheel-inventory/v1/{dist_info}/files/{tail}");
        paths::portable(&target)?;
        proof.notices.push(NoticeProof {
            target,
            record_path: path.clone(),
            role,
            evidence: actual.clone(),
        });
    }
    proof.recheck()?;
    let mut plan = ResourcePlan::from_request(
        Request {
            schema_version: 1,
            modules: requested
                .into_iter()
                .map(|(module, files)| ModuleRequest { module, files })
                .collect(),
        },
        sources,
    )?;
    plan.wheel = Some(proof);
    Ok(plan)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn automatic_license_requires_text_not_explicit_opaque_data() {
        license_text("License\n\t许可\r\n".as_bytes()).unwrap();
        for bytes in [
            &b""[..],
            &b" \r\n\t"[..],
            &b"opaque\x00text"[..],
            &b"\xff\x01"[..],
        ] {
            assert!(license_text(bytes).is_err());
        }
        byte_data("selected", b"\xff\x01", Some(0o644), 0o644).unwrap();
    }
}
