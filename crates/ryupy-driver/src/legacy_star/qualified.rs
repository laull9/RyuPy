//! 限定普通叶子的发布资格只来自现有完整硬包家族及签发后的实际具名站点。
//! 不增加来源、定位或相对解析权限。未证动态属性访问、回入和非普通祖先保持拒绝。
use crate::{
    Session, hard_named_sites,
    modules::{self, SourceKind, SourceModule},
    ordinary_source,
};
use ryupy_hir::legacy_star::edges;
use std::collections::{BTreeMap, BTreeSet};

pub(crate) mod effect;

pub(crate) fn sources(
    sess: &Session,
    sources: &[SourceModule],
    selected: &BTreeSet<usize>,
    named: &hard_named_sites::Plan,
) -> BTreeSet<String> {
    let by_name: BTreeMap<_, _> = sources
        .iter()
        .enumerate()
        .map(|(i, s)| (s.name.as_str(), i))
        .collect();
    if by_name.len() != sources.len() {
        return BTreeSet::new();
    }
    let mut consumers: BTreeMap<String, BTreeSet<usize>> = BTreeMap::new();
    for (i, s) in sources.iter().enumerate() {
        if s.package.is_empty()
            && ordinary_source::eligible(sess, s)
            && ordinary_source::physical(s)
        {
            for (_, name) in edges(&s.parsed, &s.package) {
                if name.contains('.') {
                    consumers.entry(name).or_default().insert(i);
                }
            }
        }
    }
    if consumers.is_empty() {
        return BTreeSet::new();
    }
    // 包初始化与显式导入可能先进入接收方。只在实际闭图上保守检测回入；
    // 未枚举的动态回入仍由原运行时的实际 source/target/returned-during-init 收据拒绝。
    let imports: Vec<BTreeSet<usize>> = sources
        .iter()
        .map(|s| {
            let mut requests = Vec::new();
            modules::collect_requests(&s.parsed, &s.package, &mut requests);
            requests.extend(edges(&s.parsed, &s.package).map(|(_, name)| name));
            requests
                .iter()
                .flat_map(|name| {
                    modules::package_prefixes(name)
                        .into_iter()
                        .chain(std::iter::once(name.clone()))
                })
                .filter_map(|name| by_name.get(name.as_str()).copied())
                .collect()
        })
        .collect();
    let mut out = BTreeSet::new();
    for (name, receivers) in consumers {
        let Some(&index) = by_name.get(name.as_str()) else {
            continue;
        };
        let source = &sources[index];
        if !selected.contains(&index)
            || source.kind != SourceKind::ModuleFile
            || source.package.is_empty()
            || source.name.rsplit_once('.').map(|(p, _)| p) != Some(source.package.as_str())
            || !ordinary_source::eligible(sess, source)
            || !ordinary_source::physical(source)
            || !hard_named_sites::relative_sites_verified(source, named)
        {
            continue;
        }
        let ancestors: Option<Vec<_>> = modules::package_prefixes(&source.name)
            .iter()
            .map(|part| {
                let &i = by_name.get(part.as_str())?;
                let s = &sources[i];
                (selected.contains(&i)
                    && ordinary_source::eligible(sess, s)
                    && crate::package_flow_receivers::plain_package(s)
                    && source
                        .resolved_source_path
                        .starts_with(s.resolved_source_path.parent()?))
                .then_some(i)
            })
            .collect();
        let Some(mut pending) = ancestors else {
            continue;
        };
        pending.push(index);
        let mut seen = BTreeSet::new();
        let mut reentered = false;
        while let Some(i) = pending.pop() {
            if !seen.insert(i) {
                continue;
            }
            if receivers.contains(&i) {
                reentered = true;
                break;
            }
            pending.extend(imports[i].iter().copied());
        }
        if !reentered {
            out.insert(name);
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use crate::{Session, compile_linked_locations, test_temp::Root};
    use ryupy_mir::{Callee, RuntimeFn, Rvalue, Statement};

    #[test]
    fn actual_qualified_leaf_keeps_its_relative_receipt_and_ordinary_publication() {
        let root = Root::new("qualified-leaf-publication");
        std::fs::create_dir_all(root.join("mesa/arc")).unwrap();
        let owner = "mesa/arc/leaf.py";
        let leaf =
            "from . import journal as _j\ntry:\n value=_j.value\nexcept ValueError:\n value=0\n";
        for (path, contents) in [
            ("entry.py", "from mesa.arc.leaf import *\nprint(value)\n"),
            ("mesa/__init__.py", ""),
            ("mesa/arc/__init__.py", ""),
            ("mesa/arc/journal.py", "value=1\n"),
            (owner, leaf),
        ] {
            std::fs::write(root.join(path), contents).unwrap();
        }
        let entry = root.join("entry.py");
        let compile = || {
            let mut s = Session::default();
            compile_linked_locations(&mut s, &entry, &[], true, None, false)
        };
        let (program, _, _) = compile().unwrap();
        assert!(program.hard_named_sources.contains("mesa.arc.leaf"));
        assert!(program.hard_named_sources.contains("mesa.arc.journal"));
        assert!(program.package_flow_sites.is_empty());
        let mut counts = [0; 3];
        for (_, f) in program.functions.iter() {
            for (_, b) in f.body.blocks.iter() {
                for s in &b.stmts {
                    match s {
                        Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::OpenFlowStar),
                            ..
                        }) => counts[0] += 1,
                        Statement::Eval(Rvalue::Call {
                            callee: Callee::Runtime(RuntimeFn::ImportFlowStar),
                            ..
                        }) => counts[1] += 1,
                        Statement::Assign {
                            value:
                                Rvalue::Call {
                                    callee: Callee::Runtime(RuntimeFn::PrepareHardRelativeFromList),
                                    ..
                                },
                            ..
                        } => counts[2] += 1,
                        _ => {}
                    }
                }
            }
        }
        assert_eq!(counts, [1, 1, 1]);
        std::fs::hard_link(root.join("mesa/arc/__init__.py"), root.join("copy.py")).unwrap();
        assert!(compile().is_err());
        std::fs::remove_file(root.join("copy.py")).unwrap();
        std::fs::write(
            root.join("helper.py"),
            "import sys\ndef redirect():\n sys.modules['mesa.arc.leaf'].__package__='other'\n",
        )
        .unwrap();
        std::fs::write(
            root.join(owner),
            format!("import helper as _h\n_h.redirect()\n{leaf}"),
        )
        .unwrap();
        assert!(compile().is_err());
        std::fs::write(root.join("reader.py"), "from mesa.arc.leaf import *\n").unwrap();
        std::fs::write(root.join(owner), format!("import reader as _r\n{leaf}")).unwrap();
        assert!(compile().is_err());
        std::fs::write(root.join(owner), leaf).unwrap();
        assert!(compile().is_ok());
    }
    #[test]
    fn actual_qualified_effect_rejects_opaque_warm_publication_not_named_import() {
        let root = Root::new("qualified-closed-effect");
        std::fs::create_dir_all(root.join("orchard")).unwrap();
        for (path, text) in [
            ("orchard/__init__.py", ""),
            (
                "orchard/leaf.py",
                "try:\n value=['warm']\nexcept ValueError:\n value=['other']\n",
            ),
            (
                "entry.py",
                "import operator,builtins\nfrom orchard import leaf\nedit=operator.attrgetter('setattr')(builtins)\nedit(leaf,'__package__','renamed')\nfrom orchard.leaf import *\nprint(value)\n",
            ),
        ] {
            std::fs::write(root.join(path), text).unwrap();
        }
        let entry = root.join("entry.py");
        let mut s = Session::default();
        assert!(compile_linked_locations(&mut s, &entry, &[], true, None, false).is_err());
        assert!(s.render_diagnostics(false).contains("闭合值/效果"));
        assert!(s.render_diagnostics(false).contains("未证不透明方法调用"));
        std::fs::write(&entry,"import operator,builtins\nfrom orchard import leaf\nedit=operator.attrgetter('setattr')(builtins)\nedit(leaf,'__package__','renamed')\nfrom orchard.leaf import value\nprint(value)\n").unwrap();
        let mut s = Session::default();
        assert!(compile_linked_locations(&mut s, &entry, &[], true, None, false).is_ok());
    }
    #[test]
    fn actual_file_entry_none_package_is_inert_and_not_a_qualified_effect_escape() {
        let root = Root::new("qualified-entry-package-none");
        std::fs::create_dir_all(root.join("cove")).unwrap();
        for (path, text) in [
            ("cove/__init__.py", ""),
            (
                "cove/leaf.py",
                "try:\n value=['actual']\nexcept ValueError:\n value=['fallback']\n",
            ),
            (
                "entry.py",
                "from cove.leaf import *\nprint(__package__ is None,value)\n",
            ),
        ] {
            std::fs::write(root.join(path), text).unwrap();
        }
        let mut s = Session::default();
        let entry = root.join("entry.py");
        let compiled = compile_linked_locations(&mut s, &entry, &[], true, None, false);
        assert!(compiled.is_ok(), "{}", s.render_diagnostics(false));
        // None is only the genuine initializer, not permission to write it again.
        std::fs::write(
            &entry,
            "from cove.leaf import *\n__package__=None\nprint(__package__ is None,value)\n",
        )
        .unwrap();
        let mut s = Session::default();
        assert!(compile_linked_locations(&mut s, &entry, &[], true, None, false).is_err());
        assert!(s.render_diagnostics(false).contains("闭合值/效果"));
    }
    #[test]
    fn actual_linked_effect_negative_cases_are_not_published() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../tests/fixtures/qualified_exception_effect_guards");
        // 逐项真实闭合 MIR 失败；不把一般导入失败伪装成此证书的拒绝。
        for (name, reason) in [
            ("warm_spec_star", "未证不透明方法调用"),
            ("getter_setter_star", "尚无非普通入口函数效果证明"),
            ("module_escape_list", "对象逃入容器"),
            ("module_export_escape", "公开发布对象外逃"),
            ("unknown_attr_fallback", "属性无实际导出槽或子模块"),
            ("parent_live_path_empty", "非初始模块协议写"),
            ("parent_cache_alias", "SetItem"),
            ("other_module_none", "非初始模块协议写"),
        ] {
            let entry = root.join(name).join("entry.py").canonicalize().unwrap();
            let mut sess = Session::default();
            assert!(
                compile_linked_locations(&mut sess, &entry, &[], true, None, false).is_err(),
                "{name}"
            );
            let diagnostics = sess.render_diagnostics(false);
            assert!(
                diagnostics.contains("闭合值/效果") && diagnostics.contains(reason),
                "{name}: {diagnostics}"
            );
        }
    }
}
