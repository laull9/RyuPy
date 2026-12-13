// 仅加载运行两版 CP 的原输入。不枚举导出名；编译时按真实图恢复每条边。
use super::*;

#[test]
fn issue_source_bound_root_cases() -> Result<()> {
    let temp = std::path::PathBuf::from(std::env::var_os("RUNNER_TEMP").context("缺临时根")?);
    let target = temp.join("ordered-root-images");
    fs::create_dir(&target)?;
    for name in [
        "rootImplicit",
        "rootOmit",
        "rootRepeat",
        "rootPrefix",
        "rootHook",
    ] {
        let inputs = temp.join("ordered-root-source").join(name);
        let root = Root::new("root-stars");
        fs::create_dir(root.join("pkg"))?;
        for path in [
            "main.py",
            "pkg/__init__.py",
            "pkg/core.py",
            "pkg/left.py",
            "pkg/last.py",
        ] {
            let raw = fs::read(inputs.join(path))?;
            fs::write(root.join(path), raw)?;
        }
        let graph = Trial::load(root, "pkg", &["core", "left", "last"])?;
        let frozen = graph.freeze().context(name)?;
        let units = modules(&frozen).context(name)?;
        for source in &graph.sources {
            let tail = source
                .resolved_source_path
                .strip_prefix(graph.root.as_path())?;
            ensure!(fs::read(inputs.join(tail))? == source.text.as_bytes());
        }
        let (_, sites) = frozen.lower("pkg")?;
        let edges: Vec<_> = sites.iter().map(|s| (s.line, s.member.as_str())).collect();
        ensure!(edges == [(4, "core"), (7, "last")]);
        ensure!(sites[0].target != sites[1].target);
        let mut swapped = modules(&frozen)?;
        let package = swapped
            .iter_mut()
            .find(|m| m.info.name == "pkg")
            .context("缺包")?;
        let body = &mut package.functions[package.main].body;
        let mut positions = Vec::new();
        for (i, id) in body.root.iter().enumerate() {
            if matches!(
                body.stmts[*id].kind,
                StmtKind::ImportFrom {
                    star_explicit: Some(_),
                    ..
                }
            ) {
                positions.push(i);
            }
        }
        ensure!(positions.len() == 2);
        body.root.swap(positions[0], positions[1]);
        ensure!(PeTrial::build(&frozen.1, &swapped).is_err(), "颠倒边次序");
        let proof = PeTrial::build(&frozen.1, &units).map_err(anyhow::Error::msg)?;
        ensure!(matches!(
            cil::emit_source_assembly(proof.linked(), &options("denied")),
            Err(cil::CodegenError::Unsupported(m)) if m.contains("有序星号")
        ));
        let image = cil::emit_ordered_probe(&proof, &options(name))?;
        save(&target, name, &image)?;
    }
    Ok(())
}
