//! 限定普通叶子的发布资格只来自现有完整硬包家族及签发后的实际具名站点。
//! 不增加来源、定位或相对解析权限。未证动态属性访问、回入和非普通祖先保持拒绝。
use crate::{
    Session, hard_named_sites,
    modules::{self, SourceKind, SourceModule},
    ordinary_source,
};
use ryupy_hir::legacy_star::edges;
use ryupy_syntax::ast::{
    self,
    visitor::{Visitor, walk_expr, walk_stmt},
};
use std::collections::{BTreeMap, BTreeSet};

// 这不是变量的静态类型推断。新的限定发布域不承担未知名字/属性协议写入，
// 既有普通导入和原 flow 不受此检查影响。
fn dynamic_metadata(name: &str) -> bool {
    matches!(
        name,
        "__dict__"
            | "__spec__"
            | "__getattribute__"
            | "__setattr__"
            | "__delattr__"
            | "__import__"
            | "getattr"
            | "setattr"
            | "delattr"
            | "globals"
            | "locals"
            | "vars"
            | "exec"
            | "eval"
    )
}

fn identity_name(name: &str) -> bool {
    matches!(name, "__package__" | "__spec__" | "__name__" | "__loader__")
}

#[derive(Default)]
struct MetadataWrites(bool);
impl<'a> Visitor<'a> for MetadataWrites {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        match stmt {
            ast::Stmt::ImportFrom(i) => {
                self.0 |= i.names.iter().any(|n| dynamic_metadata(n.name.as_str()));
            }
            ast::Stmt::FunctionDef(d) => self.0 |= identity_name(d.name.as_str()),
            ast::Stmt::ClassDef(d) => self.0 |= identity_name(d.name.as_str()),
            _ => {}
        }
        if !self.0 {
            walk_stmt(self, stmt);
        }
    }
    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        match expr {
            ast::Expr::Name(n) => {
                self.0 |= dynamic_metadata(n.id.as_str())
                    || (identity_name(n.id.as_str())
                        && matches!(n.ctx, ast::ExprContext::Store | ast::ExprContext::Del));
            }
            ast::Expr::Attribute(a) => {
                self.0 |= dynamic_metadata(a.attr.as_str())
                    || (identity_name(a.attr.as_str())
                        && matches!(a.ctx, ast::ExprContext::Store | ast::ExprContext::Del));
            }
            _ => {}
        }
        if !self.0 {
            walk_expr(self, expr);
        }
    }
}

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
    let mut metadata = MetadataWrites::default();
    for s in sources {
        metadata.visit_body(&s.parsed.module.body);
        if metadata.0 {
            return BTreeSet::new();
        }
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
}
