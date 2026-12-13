//! 正反例使用真实文件及流水线，不用试验入口生成可执行程序集。
use super::*;

const BODY: &str = "import re\nbefore = re\nfrom .left import *\nmid = re\nfrom .last import *\nafter = re\nlate = label\n";
fn fixture(body: &str) -> Result<Trial> {
    let root = Root::new("ordered-sibling");
    fs::create_dir(root.join("pkg"))?;
    for (path, text) in [
        ("main.py", "import pkg\n"),
        ("pkg/__init__.py", "from .core import *\n"),
        ("pkg/core.py", body),
        ("pkg/left.py", "re = 10\nlabel = 20\n"),
        ("pkg/last.py", "__all__ = ['re']\nre = 30\nlabel = 40\n"),
    ] {
        fs::write(root.join(path), text)?;
    }
    Trial::load(root, "pkg", &["core", "left", "last"])
}

#[test]
fn ordered_sites_preserve_real_reads_and_rebindings() -> Result<()> {
    let t = fixture(BODY)?;
    let f = t.freeze()?;
    for name in ["pkg", "pkg.core"] {
        let (owner, info) = f.unit(name)?;
        let (_, d) = ryupy_hir::lower_module(&owner.parsed, &info, &owner.text);
        assert!(d.iter().any(|d| d.code == Some("E0100")), "{d:?}");
    }
    for name in ["pkg", "pkg.left", "pkg.last"] {
        compile(&f, name)?;
    }
    let (program, edges) = compile(&f, "pkg.core")?;
    assert_eq!(edges.len(), 2);
    assert_eq!(edges.iter().map(|e| e.line).collect::<Vec<_>>(), [3, 5]);
    let main = &program.functions[program.entry];
    let mut calls = Vec::new();
    for stmt in &main.body.blocks[main.body.entry].stmts {
        if let Statement::Assign { value, .. } | Statement::Eval(value) = stmt
            && let Rvalue::Call { callee: Callee::Runtime(op), args } = value
        {
            assert!(!matches!(op, RuntimeFn::InstanceRelativeImport | RuntimeFn::InstanceRelativeImportAttr));
            if matches!(op, RuntimeFn::InstanceLoadName | RuntimeFn::InstanceOrderedSibling)
                && let Some(Operand::Const(Constant::Str(member))) = args.get(1)
                && matches!(member.as_str(), "re" | "label" | "left" | "last")
            {
                calls.push((*op, member.as_str()));
            }
        }
    }
    use RuntimeFn::{InstanceLoadName as Read, InstanceOrderedSibling as StarOp};
    assert_eq!(calls, [(Read, "re"), (StarOp, "left"), (Read, "re"), (StarOp, "last"),
        (Read, "re"), (Read, "label")]);
    Ok(())
}

#[test]
fn forged_graph_nodes_are_not_issued() -> Result<()> {
    for mutation in 0..12 {
        let mut t = fixture(BODY)?;
        let core = t.sources.iter().position(|s| s.name == "pkg.core").unwrap();
        let left = t.sources.iter().position(|s| s.name == "pkg.left").unwrap();
        let path = t.sources[left].resolved_source_path.clone();
        match mutation {
            0 => t.sources[left].hard = false,
            1 => t.sources[core].candidate = true,
            2 => t.sources[left].kind = SourceKind::Package,
            3 => t.sources[left].parsed.file = t.sources[core].parsed.file,
            4 => t.sources[core].package = "other".into(),
            5 => t.sources[core].logical_source = "other/core.py".into(),
            6 => {
                let owner = &mut t.sources[core];
                let other = BODY.replacen(".left", ".last", 1);
                owner.parsed = ryupy_syntax::parse(owner.parsed.file, &other).0;
            }
            7 => fs::write(path, "re = 11\nlabel = 20\n")?,
            8 => fs::hard_link(&path, t.root.join("alias.py"))?,
            9 => {
                let other = t.root.join("other.py");
                fs::rename(&path, &other)?;
                std::os::unix::fs::symlink(other, path)?;
            }
            10 => t.sources[left].name = "pkg.last".into(),
            _ => {
                fs::create_dir(t.root.join("pkg/left"))?;
                fs::write(t.root.join("pkg/left/__init__.py"), "")?;
            }
        }
        assert!(t.freeze().is_err(), "mutation {mutation}");
    }
    Ok(())
}

#[test]
fn path_is_exact_not_a_stem_or_normalized_alias() -> Result<()> {
    let other = fixture(BODY)?;
    for name in ["pkg", "pkg.core", "pkg.left"] {
        let mut t = fixture(BODY)?;
        let i = t.sources.iter().position(|s| s.name == name).unwrap();
        let file = &t.sources[i].file;
        let variants = [
            other.root.join("pkg").join(file),
            t.root.join("pkg/.").join(file),
            t.root.join("pkg/../pkg").join(file),
            t.root.join("pkg//").join(file),
        ];
        for alias in variants {
            assert!(alias.is_file());
            t.sources[i].resolved_source_path = alias;
            assert!(t.freeze().is_err());
        }
    }
    Ok(())
}

#[test]
fn ordinary_selection_does_not_widen() -> Result<()> {
    for mutation in 0..7 {
        let mut t = fixture(BODY)?;
        match mutation {
            0 => t.session.experimental_package_globals = false,
            1 => t.session.cpython_entry = true,
            2 => t.session.native_aot_package = true,
            3 => t.session.trace_product_v1 = true,
            4 => t.session.experimental_stock_module_namespaces = true,
            5 => t.session.instance_modules.retain(|s| s != "pkg.left"),
            _ => t.session.fixed_binding_build = true,
        }
        assert!(t.freeze().is_err());
    }
    for rejected in [
        "from .absent import *\n", "from .core import *\n", "from ..left import *\n",
        "from pkg.left import *\n", "from .left.deep import *\n",
        "if True:\n    from .left import *\n",
    ] {
        let t = fixture(rejected)?;
        assert!(t.freeze()?.lower("pkg.core").is_err(), "{rejected}");
    }
    Ok(())
}

#[test]
fn wrong_association_same_range_or_changed_owner_fails() -> Result<()> {
    let t = fixture(BODY)?;
    let f = t.freeze()?;
    let (m, info) = f.unit("pkg.core")?;
    let left = f.unit("pkg.left")?.0.parsed.file;
    let last = f.unit("pkg.last")?.0.parsed.file;
    let (forged, d) = ryupy_hir::lower::lower_ordered_contract(&m.parsed, &info, &m.text, &f.1,
        &[("left".into(), last), ("last".into(), left)]);
    assert!(d.iter().any(|d| d.code == Some("E0100")), "{d:?}");
    assert!(f.verify("pkg.core", &forged).is_err());
    let (genuine, _) = f.lower("pkg.core")?;
    let other = fixture(BODY)?;
    let other_graph = other.freeze()?;
    assert_eq!(other_graph.unit("pkg.core")?.0.parsed.file, genuine.file);
    assert!(other_graph.verify("pkg.core", &genuine).is_err());
    assert!(t.freeze()?.verify("pkg.core", &genuine).is_err());
    for mutation in 0..4 {
        let (mut hir, _) = f.lower("pkg.core")?;
        let body = &mut hir.functions[hir.main].body;
        let stmt = body.stmts.iter_mut().find(|(_, s)| matches!(&s.kind,
            StmtKind::ImportFrom { star_explicit: Some(Star::Ordered(_)), .. })).unwrap().1;
        match mutation {
            0 => stmt.range = Default::default(),
            1 => hir.file = left,
            2 => hir.info.name = "pkg.last".into(),
            _ => if let StmtKind::ImportFrom { relative, module, .. } = &mut stmt.kind {
                *relative = Some((1, "last".to_owned()));
                *module = "pkg.last".to_owned();
            },
        }
        assert!(f.verify("pkg.core", &hir).is_err());
        let types = ryupy_ty::check_module(&hir).0;
        let (_, _, d) = mir::build_program(&hir, &types);
        assert!(d.iter().any(|d| d.code == Some("E0300")), "{d:?}");
    }
    Ok(())
}

fn star_stmt(stmt: &Statement) -> bool {
    matches!(stmt, Statement::Eval(Rvalue::Call {
        callee: Callee::Runtime(RuntimeFn::InstanceOrderedSibling), ..
    }))
}

#[test]
fn only_frozen_current_state_and_order_are_admitted() -> Result<()> {
    let t = fixture(BODY)?;
    let f = t.freeze()?;
    for mutation in 0..11 {
        let (mut p, edges) = compile(&f, "pkg.core")?;
        let main = &mut p.functions[p.entry];
        let stmts = &mut main.body.blocks[main.body.entry].stmts;
        let i = stmts.iter().position(star_stmt).unwrap();
        let j = stmts.iter().rposition(star_stmt).unwrap();
        match mutation {
            0 => { stmts.remove(i); }
            1 => stmts.swap(i, j),
            2 => stmts.insert(i, stmts[i].clone()),
            3 => main.instance_capabilities.relative_from_import = false,
            10 => stmts[i] = Statement::Assign {
                dest: main.module_state.unwrap(),
                value: match &stmts[i] {
                    Statement::Eval(value) => value.clone(),
                    _ => unreachable!(),
                },
            },
            4 => stmts[i] = Statement::Eval(Rvalue::CallWithArgs {
                callee: RuntimeFn::InstanceOrderedSibling, prefix: vec![], args: vec![],
            }),
            _ => if let Statement::Eval(Rvalue::Call { args, .. }) = &mut stmts[i] {
                match mutation {
                    5 => args[0] = Operand::Const(Constant::Null),
                    6 => args[1] = args[0].clone(),
                    7 => args.push(Operand::Const(Constant::Null)),
                    8 => args[1] = Operand::Const(Constant::Str("x.y".into())),
                    _ => args[1] = Operand::Const(Constant::Str("last".into())),
                }
            },
        }
        if (3..9).contains(&mutation) || mutation == 10 {
            assert!(mir::validate::validate(&p).is_err(), "mutation {mutation}");
        }
        assert!(check_calls(&p, &edges).is_err(), "mutation {mutation}");
    }
    Ok(())
}

#[test]
fn every_emission_path_stops_before_any_unwired_abi() -> Result<()> {
    use ryupy_codegen_cil as cil;
    let t = fixture(BODY)?;
    let f = t.freeze()?;
    let (owner, info) = f.unit("pkg.core")?;
    let (p, _) = compile(&f, "pkg.core")?;
    let linked = mir::link(vec![(p, mir::UnitMeta {
        execution: mir::ModuleExecutionKind::InstanceGlobals,
        instance_capabilities: info.instance_capabilities,
        environment_reason: "explicit-instance".into(),
        location: mir::ModuleLocation::SourceAbsolute(owner.resolved_source_path.display().to_string()),
        file_backed_by_global: true, is_package: false, protected_exports: vec![],
        name: info.name, package: info.package, file: info.file, exports: vec![],
    })], 0);
    let opts = cil::EmitOptions { assembly_name: "Probe".into(), entry_source_path: None };
    let errors = [
        cil::emit_assembly(&linked, &opts).err(),
        cil::emit_assembly_with_report(&linked, &opts).err(),
        cil::dump_cil(&linked, &opts).err(),
        cil::emit_source_assembly(&linked, &opts).err(),
        cil::emit_source_assembly_with_report(&linked, &opts).err(),
        cil::dump_source_cil(&linked, &opts).err(),
    ];
    for result in errors {
        assert!(matches!(result, Some(cil::CodegenError::Unsupported(ref message))
            if message.contains("有序星号")), "{result:?}");
    }
    Ok(())
}
