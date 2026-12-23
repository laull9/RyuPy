//! 同一包的直接导入与普通叶子星号重名；匹配语法只为收窄准入，不证明值相等。
use super::{Leaves, edges};
use ryupy_base::{Ranged, TextRange};
use ryupy_syntax::ParsedModule;
use ryupy_syntax::ast::{
    self,
    visitor::{Visitor, walk_expr, walk_stmt},
};
use std::collections::{BTreeMap, BTreeSet};

// None: import key，Some(peer): from .peer import key。两个普通文件必须在同一包中。
pub(super) type Imports = BTreeMap<String, Option<String>>;

pub(super) fn direct(body: &[ast::Stmt], before: Option<TextRange>) -> Imports {
    let mut plain = Imports::new();
    let mut seen = BTreeSet::new();
    for stmt in body {
        let (aliases, direct, peer) = match stmt {
            ast::Stmt::Import(i) => (&i.names[..], true, None),
            ast::Stmt::ImportFrom(i) => {
                let peer = i.module.as_ref().filter(|n| !n.as_str().contains('.'));
                (
                    &i.names[..],
                    i.level == 1 && peer.is_some(),
                    peer.map(|s| s.to_string()),
                )
            }
            _ => continue,
        };
        for alias in aliases {
            let raw = alias.name.as_str();
            let key = alias
                .asname
                .as_ref()
                .map_or_else(|| raw.split('.').next().unwrap_or(raw), |n| n.as_str());
            if !seen.insert(key) {
                plain.remove(key);
            } else if direct
                && alias.asname.is_none()
                && key == raw
                && !key.starts_with('_')
                && key != "*"
                && before.is_none_or(|limit| stmt.range().end() <= limit.start())
            {
                plain.insert(key.to_owned(), peer.clone());
            }
        }
    }
    plain
}

// 基类、装饰和其它布局入口不能借撤销异常导入认证而获得权限，内层作用域也保守拒绝。
#[derive(Default)]
struct Protected {
    names: BTreeSet<String>,
    special: bool,
}

impl<'a> Visitor<'a> for Protected {
    fn visit_stmt(&mut self, stmt: &'a ast::Stmt) {
        self.special = true;
        let decorators = match stmt {
            ast::Stmt::ClassDef(c) => {
                if let Some(args) = &c.arguments {
                    for base in &args.args {
                        self.visit_expr(base);
                    }
                    for kw in &args.keywords {
                        self.visit_expr(&kw.value);
                    }
                }
                &c.decorator_list[..]
            }
            ast::Stmt::FunctionDef(f) => &f.decorator_list[..],
            _ => &[],
        };
        for d in decorators {
            self.visit_expr(&d.expression);
        }
        self.special = false;
        walk_stmt(self, stmt);
    }

    fn visit_expr(&mut self, expr: &'a ast::Expr) {
        if self.special
            && let ast::Expr::Name(n) = expr
        {
            self.names.insert(n.id.to_string());
        }
        walk_expr(self, expr);
    }
}

pub(super) fn accepted(
    parsed: &ParsedModule,
    info: &crate::ModuleInfo,
    range: TextRange,
    leaves: &Leaves,
    imported: &Imports,
    conflicts: &BTreeSet<&str>,
) -> bool {
    let Some((parent, owner)) = info.name.rsplit_once('.') else {
        return false;
    };
    if info.package.is_empty()
        || parent != info.package
        || info.file != format!("{owner}.py")
        || !info.resolve_file_at_runtime
        || info.instance_globals
        || info.stock_thin_functions
        || info.foreign_class_construction
        || info.introspection_profile
        || info.instance_capabilities != Default::default()
        || leaves.contains_key(&info.name)
    {
        return false;
    }
    // 不能对同一接收方混入旧 facade 特例或 __all__；否则撤销导入认证会影响另一条边。
    let body = &parsed.module.body;
    for (site, source) in edges(parsed, parent) {
        if !leaves.get(&source).is_some_and(|p| !p.explicit && !p.facade && !p.flow)
            || !body.iter().any(|stmt| {
                matches!(stmt, ast::Stmt::ImportFrom(i) if i.range == site && i.level == 1
                    && i.module.as_ref().is_some_and(|m| !m.as_str().contains('.') && m.as_str() != owner))
            })
        {
            return false;
        }
    }
    let prior = direct(body, Some(range));
    let mut protected = Protected::default();
    protected.visit_body(body);
    let (written, attributes) = crate::exception_imports::binding_writes(body);
    let assigned = crate::scope::collect_assigned_names(body);
    let imports = crate::imports::collect_imports(body, parent);
    conflicts.iter().all(|&name| {
        let id = crate::Name::from(name);
        prior.contains_key(name)
            && prior.get(name) == imported.get(name)
            && imports.iter().filter(|r| r.bind == name).count() == 1
            && !protected.names.contains(name)
            && !written.contains(&id)
            && !attributes.contains_key(&id)
            && !assigned.iter().any(|(n, _)| n == &id)
    })
}

#[cfg(test)]
#[path = "overlap_tests.rs"]
mod tests;
