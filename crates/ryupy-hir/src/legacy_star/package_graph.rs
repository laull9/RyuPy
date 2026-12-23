//! 由静态包正文生成完整站点表；重复来源保留不同位置，来源资格只检查一次。
use super::{StarExports, package_pair::closed_source};
use ast::visitor::{Visitor, walk_expr, walk_stmt};
use ryupy_base::{StableStarRole, TextRange};
use ryupy_syntax::{ParsedModule, ast};
use std::{collections::BTreeMap, sync::Arc};
pub struct PackageGraph {
    owner: String,
    sites: BTreeMap<String, Arc<rustc_hash::FxHashMap<TextRange, u32>>>,
    count: u32,
}
#[derive(Default)]
struct All {
    stars: usize,
    imports: usize,
    dynamic: bool,
}
impl<'a> Visitor<'a> for All {
    fn visit_stmt(&mut self, s: &'a ast::Stmt) {
        if matches!(s, ast::Stmt::Import(_) | ast::Stmt::ImportFrom(_)) {
            self.imports += 1;
        }
        if matches!(s,ast::Stmt::ImportFrom(f) if f.names.iter().any(|a|a.name.as_str()=="*")) {
            self.stars += 1;
        }
        walk_stmt(self, s);
    }
    fn visit_expr(&mut self, e: &'a ast::Expr) {
        if matches!(e,ast::Expr::Name(n) if matches!(n.id.as_str(),"__import__"|"eval"|"exec")) {
            self.dynamic = true;
        }
        walk_expr(self, e);
    }
}
impl PackageGraph {
    pub fn new(owner: &str, body: &ParsedModule) -> Option<Self> {
        if owner.is_empty()
            || owner.contains(['.', ','])
            || !crate::validate_package_aot_direct_globals(body).is_empty()
        {
            return None;
        }
        Self::collect(owner, owner, body, false)
    }
    /// DAG 每节点自行出具站点表；非根成员不继承包的命名空间或 globals 能力。
    pub fn dag(root: &str, owner: &str, body: &ParsedModule) -> Option<(Self, bool)> {
        let classes = Self::body(root, owner, body)?;
        Some((Self::collect(root, owner, body, true)?, classes))
    }
    pub(super) fn body(root: &str, owner: &str, body: &ParsedModule) -> Option<bool> {
        if root.is_empty()
            || root.contains(['.', ',', '|', ';'])
            || (root != owner
                && !owner
                    .rsplit_once('.')
                    .is_some_and(|(p, c)| p == root && !c.is_empty() && c != "__init__"))
        {
            return None;
        }
        let mut classes = false;
        if root == owner {
            if !crate::validate_package_aot_direct_globals(body).is_empty()
                || !transparent_root(body)
            {
                return None;
            }
        } else {
            for stmt in &body.module.body {
                match stmt {
                    ast::Stmt::ClassDef(c) => {
                        classes = true;
                        if c.name.as_str().starts_with("__")
                            || !c.decorator_list.is_empty()
                            || c.type_params.is_some()
                            || c.arguments.is_some()
                            || !c.body.iter().all(|s| {
                                matches!(s, ast::Stmt::FunctionDef(f) if plain_fun(f))
                                    || matches!(s, ast::Stmt::Pass(_))
                            })
                        {
                            return None;
                        }
                    }
                    ast::Stmt::FunctionDef(f) if plain_fun(f) => {}
                    ast::Stmt::Pass(_) | ast::Stmt::ImportFrom(_) => {}
                    ast::Stmt::Assign(a)
                        if matches!(&a.targets[..], [ast::Expr::Name(_)]) && passive(&a.value) => {}
                    ast::Stmt::Expr(e) if matches!(&*e.value, ast::Expr::StringLiteral(_)) => {}
                    _ => return None,
                }
            }
            if !crate::instance_ast_supported(
                body,
                ryupy_base::InstanceCapabilities {
                    relative_from_import: true,
                    ordinary_name_handlers: true,
                    aot_class_guards: classes,
                    ..Default::default()
                },
            ) {
                return None;
            }
        }
        Some(classes)
    }
    fn collect(root: &str, owner: &str, body: &ParsedModule, dag: bool) -> Option<Self> {
        let mut scan = All::default();
        scan.visit_body(&body.module.body);
        if scan.dynamic
            || scan.stars > ryupy_base::MAX_PACKAGE_STAR_SITES
            || (scan.stars == 0 && (!dag || root == owner))
            || (dag && scan.imports != scan.stars)
        {
            return None;
        }
        let mut groups: BTreeMap<String, rustc_hash::FxHashMap<TextRange, u32>> = BTreeMap::new();
        let mut index = 0;
        for stmt in &body.module.body {
            let ast::Stmt::ImportFrom(i) = stmt else {
                continue;
            };
            if !i.names.iter().any(|a| a.name.as_str() == "*") {
                continue;
            }
            let child = i.module.as_ref()?.as_str();
            if i.level != 1
                || child.is_empty()
                || child == "__init__"
                || child.contains(['.', ','])
                || !matches!(&i.names[..],[a] if a.name.as_str()=="*" && a.asname.is_none())
            {
                return None;
            }
            groups
                .entry(format!("{root}.{child}"))
                .or_default()
                .insert(i.range, index);
            index += 1;
        }
        if index as usize != scan.stars {
            return None;
        }
        Some(Self {
            owner: owner.to_owned(),
            sites: groups.into_iter().map(|(k, v)| (k, Arc::new(v))).collect(),
            count: index,
        })
    }
    pub fn ordered_sources(&self) -> Vec<&str> {
        let mut order = vec![""; self.count as usize];
        for (name, sites) in &self.sites {
            for index in sites.values() {
                order[*index as usize] = name;
            }
        }
        order
    }
    pub fn count(&self) -> u32 {
        self.count
    }
    pub fn sources(&self) -> impl Iterator<Item = &str> {
        self.sites.keys().map(String::as_str)
    }
    pub fn leaf(&self, child: &str, leaf: &ParsedModule) -> Option<StarExports> {
        if !closed_source(leaf) {
            return None;
        }
        self.plan(child, StableStarRole::PackageGraphOwner(self.count))
    }
    pub fn dag_target(&self, child: &str) -> Option<StarExports> {
        self.plan(child, StableStarRole::PackageDagNode(self.count))
    }
    fn plan(&self, child: &str, role: StableStarRole) -> Option<StarExports> {
        let table = self.sites.get(child)?;
        Some(StarExports {
            graph_sites: Some(table.clone()),
            instance: Some((
                self.owner.clone(),
                *table.iter().min_by_key(|(_, i)| **i)?.0,
                role,
            )),
            direct: Default::default(),
            facade: false,
            explicit: false,
            names: vec![],
        })
    }
}

fn passive(e: &ast::Expr) -> bool {
    match e {
        ast::Expr::Name(n) => !n.id.as_str().starts_with("__"),
        ast::Expr::NumberLiteral(_)
        | ast::Expr::StringLiteral(_)
        | ast::Expr::NoneLiteral(_)
        | ast::Expr::BooleanLiteral(_) => true,
        ast::Expr::List(l) => l.elts.iter().all(passive),
        ast::Expr::Tuple(t) => t.elts.iter().all(passive),
        _ => false,
    }
}
fn plain_fun(f: &ast::StmtFunctionDef) -> bool {
    !f.is_async
        && !f.name.as_str().starts_with("__")
        && f.decorator_list.is_empty()
        && f.type_params.is_none()
        && f.returns.is_none()
        && f.parameters.vararg.is_none()
        && f.parameters.kwarg.is_none()
        && f.parameters
            .iter()
            .all(|p| p.annotation().is_none() && p.default().is_none())
        && f.body.iter().all(|s| {
            matches!(s, ast::Stmt::Pass(_))
                || matches!(s,ast::Stmt::Return(r) if r.value.as_ref().is_none_or(|v|passive(v)))
        })
}

// 根允许已有权威包字典 ABI 的简单顺序语句，不把反射、动态函数值或隐藏导入当作证明。
// 应用普通对象的方法调用不是来源权限：执行期间所有额外的原生导入还要被运行时事务拒绝。
fn transparent_root(p: &ParsedModule) -> bool {
    let functions: std::collections::BTreeSet<_> = p
        .module
        .body
        .iter()
        .filter_map(|s| {
            if let ast::Stmt::FunctionDef(f) = s {
                Some(f.name.as_str())
            } else {
                None
            }
        })
        .collect();
    fn expr(e: &ast::Expr, names: &std::collections::BTreeSet<&str>) -> bool {
        match e {
            ast::Expr::Call(c) => {
                let known = match &*c.func {
                    ast::Expr::Name(n) => {
                        n.id.as_str() == "globals" || names.contains(n.id.as_str())
                    }
                    ast::Expr::Attribute(a) => {
                        !a.attr.as_str().starts_with('_')
                            && matches!(&*a.value,ast::Expr::Name(n) if !n.id.as_str().starts_with('_'))
                    }
                    _ => false,
                };
                known
                    && c.arguments.keywords.is_empty()
                    && c.arguments.args.iter().all(|a| expr(a, names))
            }
            ast::Expr::UnaryOp(u) => matches!(&*u.operand, ast::Expr::NumberLiteral(_)),
            _ => passive(e),
        }
    }
    p.module.body.iter().all(|s| match s{
        ast::Stmt::Pass(_)|ast::Stmt::ImportFrom(_)=>true,
        ast::Stmt::Expr(e)=>expr(&e.value,&functions),
        ast::Stmt::Assign(a)=>matches!(&a.targets[..],[ast::Expr::Name(n)] if !n.id.as_str().starts_with("__") || n.id.as_str()=="__all__") && expr(&a.value,&functions),
        ast::Stmt::FunctionDef(f)=> !f.is_async && !f.name.as_str().starts_with("__") && f.decorator_list.is_empty() && f.type_params.is_none() && f.returns.is_none() && f.parameters.iter().all(|p|p.default().is_none() && p.annotation().is_none()) && f.body.iter().all(|s|matches!(s,ast::Stmt::Pass(_)) || matches!(s,ast::Stmt::Return(r) if r.value.as_ref().is_none_or(|e|expr(e,&functions)))),
        _=>false
    })
}
