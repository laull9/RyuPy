//! 用同一接收方真实 AST 的直属语句构造混合站点，记录根包最早确定绑定的位置；不发布 Python 值。
use super::{PackageGraph, StarExports};
use ast::visitor::{Visitor, walk_expr, walk_stmt};
use ryupy_base::{StableStarRole, TextRange, mixed_fromlist::MixedFrom};
use ryupy_syntax::{ParsedModule, ast};
use std::{collections::BTreeMap, sync::Arc};
#[derive(Default)]
struct Count {
    imports: usize,
    unknown: bool,
}
impl<'a> Visitor<'a> for Count {
    fn visit_stmt(&mut self, s: &'a ast::Stmt) {
        if matches!(s, ast::Stmt::ImportFrom(_) | ast::Stmt::Import(_)) {
            self.imports += 1;
        }
        walk_stmt(self, s);
    }
    fn visit_expr(&mut self, e: &'a ast::Expr) {
        if matches!(e,ast::Expr::Name(n) if matches!(n.id.as_str(),"__import__"|"exec"|"eval")) {
            self.unknown = true;
        }
        walk_expr(self, e);
    }
}
pub struct MixedNode {
    pub sites: Vec<(String, MixedFrom)>,
    pub first: BTreeMap<String, usize>,
    pub class: bool,
    ranges: BTreeMap<String, rustc_hash::FxHashMap<TextRange, u32>>,
    owner: String,
}
impl MixedNode {
    pub fn new(root: &str, owner: &str, p: &ParsedModule) -> Option<Self> {
        let class = PackageGraph::body(root, owner, p)?;
        let mut count = Count::default();
        count.visit_body(&p.module.body);
        if count.unknown || count.imports > ryupy_base::MAX_PACKAGE_STAR_SITES {
            return None;
        }
        let mut first = BTreeMap::new();
        let mut sites = Vec::new();
        let mut ranges: BTreeMap<String, rustc_hash::FxHashMap<TextRange, u32>> = BTreeMap::new();
        for s in &p.module.body {
            let i = match s {
                ast::Stmt::Assign(a) => {
                    if let [ast::Expr::Name(n)] = &a.targets[..] {
                        first.entry(n.id.to_string()).or_insert(sites.len());
                    }
                    continue;
                }
                ast::Stmt::FunctionDef(f) => {
                    first.entry(f.name.to_string()).or_insert(sites.len());
                    continue;
                }
                ast::Stmt::ImportFrom(i) => i,
                _ => continue,
            };
            if i.level != 1 || i.names.is_empty() {
                return None;
            }
            let raw = i.module.as_ref().map(|n| n.as_str());
            let target = match raw {
                None => root.to_owned(),
                Some(c) if !c.contains('.') && c != "__init__" => format!("{root}.{c}"),
                _ => return None,
            };
            let kind = if matches!(&i.names[..],[a] if a.name.as_str()=="*" && a.asname.is_none()) {
                raw?;
                MixedFrom::Star
            } else {
                let mut v = Vec::new();
                for a in &i.names {
                    let n = a.name.as_str();
                    let alias = a.asname.as_ref().map_or(n, |n| n.as_str());
                    if !MixedFrom::permits_key(n) || !MixedFrom::permits_key(alias) {
                        return None;
                    }
                    v.push((n.to_owned(), alias.to_owned()));
                    first.entry(alias.to_owned()).or_insert(sites.len() + 1);
                }
                if raw.is_some() {
                    MixedFrom::Named(v)
                } else {
                    if owner == root {
                        return None;
                    }
                    MixedFrom::Parent(v)
                }
            };
            ranges
                .entry(target.clone())
                .or_default()
                .insert(i.range, sites.len() as u32);
            sites.push((target, kind));
        }
        if sites.len() != count.imports {
            return None;
        }
        Some(Self {
            sites,
            first,
            class,
            ranges,
            owner: owner.to_owned(),
        })
    }
    pub fn targets(&self) -> super::Leaves {
        self.ranges
            .iter()
            .filter_map(|(k, m)| {
                Some((
                    k.clone(),
                    StarExports {
                        graph_sites: Some(Arc::new(m.clone())),
                        instance: Some((
                            self.owner.clone(),
                            *m.keys().next()?,
                            StableStarRole::PackageMixedNode(self.sites.len() as u32),
                        )),
                        direct: Default::default(),
                        facade: false,
                        explicit: false,
                        names: vec![],
                    },
                ))
            })
            .collect()
    }
}
